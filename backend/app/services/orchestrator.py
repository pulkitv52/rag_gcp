from __future__ import annotations

import asyncio
import base64
import json
import re
from typing import AsyncGenerator
import litellm


from app.agents.supervisor import evaluate_request
from app.agents.researcher import run_research
from app.agents.coder import run_coding
from app.agents.critic import run_audit
from app.agents.analyst import run_analysis_spec
from app.agents.visualizer import run_plotting_spec
from app.agents.modeler import run_modeling_spec
from app.services.sandbox import execute_in_sandbox
from app.core.logger import logger

SYNTHESIS_SYSTEM_PROMPT = """You are the Atlas AI Final Synthesis Agent.
You have received the outputs from a team of specialized subagents (Data Analyst, Visualizer, Modeler, Critic).
Your job is to produce a single, coherent, well-formatted final response for the user.

Guidelines:
1. Start with a clear executive summary of the dataset and analysis.
2. Outline key statistics and insights discovered in the EDA phase.
3. Present machine learning model details (performance scores, feature importances).
4. Outline any critic/auditor warnings.
5. Reference the generated charts (e.g. `correlation_matrix.png`) which are displayed in the UI dashboard.
"""


async def synthesize_final_response(
    original_prompt: str,
    plan_summary: str,
    research_result: str,
    code_result: str,
    audit_result: str,
    gemini_api_key: str | None,
) -> str:
    """Synthesizes all agent outputs into a final coherent response."""
    prompt = f"""Original User Request: {original_prompt}

Execution Plan: {plan_summary}

Research Digest:
{research_result[:3000]}

Generated Code:
{code_result[:4000]}

Security Audit:
{audit_result[:2000]}

Synthesize a comprehensive, well-formatted final answer for the user.
"""
    fallback_models = ["vertex_ai/gemini-3.5-flash"]
    for model_name in fallback_models:
        try:
            response = await litellm.acompletion(
                model=model_name,
                messages=[
                    {"role": "system", "content": SYNTHESIS_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                api_key=gemini_api_key,
            )
            result = response.choices[0].message.content.strip()
            logger.info(f"[Orchestrator] Final synthesis completed: {len(result)} chars")
            return result
        except Exception as exc:
            logger.warning(f"[Orchestrator] Synthesis with {model_name} failed: {exc}")

    return f"## Multi-Agent Result\n\n**Research:**\n{research_result}\n\n**Code:**\n{code_result}\n\n**Audit:**\n{audit_result}"


def _sse_event(event_type: str, data: dict) -> str:
    """Format a Server-Sent Events message."""
    return f"data: {json.dumps({'type': event_type, **data})}\n\n"


def _extract_python_code(text: str) -> str:
    """Helper to extract raw Python code blocks wrapped in markdown code fences."""
    match = re.search(r"```python(.*?)```", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text.strip()


async def run_orchestration_pipeline(
    user_prompt: str,
    gemini_api_key: str | None,
    file_base64: str | None = None,
    file_name: str | None = None,
) -> AsyncGenerator[str, None]:
    """
    Full multi-agent orchestration pipeline with real-time SSE streaming.
    Supports standard coding plan OR data science sandbox pipeline when a dataset is uploaded.
    """
    # -------------------------------------------------------------------------
    # Path A: Data Science & ML Sandbox Pipeline (Dataset Uploaded)
    # -------------------------------------------------------------------------
    if file_base64 and file_name:
        logger.info(f"[Orchestrator] Dataset uploaded: {file_name} â€” starting Data Science pipeline.")

        # Step 1: Supervisor creates plan
        yield _sse_event("agent_start", {
            "agent": "supervisor",
            "agent_label": "ðŸ‘‘ Supervisor",
            "message": f"Dataset {file_name} received. Preparing automated Data Science workflow...",
        })
        await asyncio.sleep(0.5)

        # Step 2: Analyst does EDA
        yield _sse_event("agent_start", {
            "agent": "researcher",  # Maps to Researcher node in UI
            "agent_label": "ðŸ” Analyst",
            "message": "Generating Python script for Exploratory Data Analysis (EDA)...",
        })
        eda_script_raw = await run_analysis_spec(file_name, user_prompt, gemini_api_key)
        eda_script = _extract_python_code(eda_script_raw)

        # Execute EDA in sandbox
        yield _sse_event("agent_step", {
            "agent": "researcher",
            "agent_label": "âš™ï¸ Sandbox Executor",
            "message": "Running EDA profiling inside isolated Docker Sandbox...",
        })
        eda_exec_result = await execute_in_sandbox(eda_script, files={file_name: file_base64})
        eda_stdout = eda_exec_result.get("stdout", "")
        eda_stderr = eda_exec_result.get("stderr", "")

        yield _sse_event("agent_step", {
            "agent": "researcher",
            "agent_label": "ðŸ” Analyst",
            "message": "EDA complete. Profile statistics extracted.",
            "stdout": eda_stdout,
            "stderr": eda_stderr,
        })

        # Step 3: Visualizer generates plots
        yield _sse_event("agent_start", {
            "agent": "coder",  # Maps to Coder node in UI
            "agent_label": "ðŸ’» Visualizer",
            "message": "Generating Matplotlib and Seaborn plotting script...",
        })
        plot_script_raw = await run_plotting_spec(file_name, user_prompt, gemini_api_key)
        plot_script = _extract_python_code(plot_script_raw)

        # Execute plotting in sandbox
        yield _sse_event("agent_step", {
            "agent": "coder",
            "agent_label": "âš™ï¸ Sandbox Executor",
            "message": "Generating visualization heatmaps inside Docker Sandbox...",
        })
        plot_exec_result = await execute_in_sandbox(plot_script, files={file_name: file_base64})
        plot_stdout = plot_exec_result.get("stdout", "")
        plot_stderr = plot_exec_result.get("stderr", "")
        output_files = plot_exec_result.get("output_files", {})  # filename -> base64_image

        yield _sse_event("agent_step", {
            "agent": "coder",
            "agent_label": "ðŸ’» Visualizer",
            "message": f"Visualizations generated: {', '.join(output_files.keys()) if output_files else 'None'}",
            "stdout": plot_stdout,
            "stderr": plot_stderr,
            "output_files": output_files,
        })

        # Step 4: ML Modeler trains scikit-learn models
        yield _sse_event("agent_start", {
            "agent": "critic",  # Maps to Auditor/Critic node in UI
            "agent_label": "ðŸ§ ML Modeler",
            "message": "Preparing feature pipelines and Random Forest training script...",
        })
        ml_script_raw = await run_modeling_spec(file_name, user_prompt, gemini_api_key)
        ml_script = _extract_python_code(ml_script_raw)

        # Execute ML training in sandbox
        yield _sse_event("agent_step", {
            "agent": "critic",
            "agent_label": "âš™ï¸ Sandbox Executor",
            "message": "Training predictive model and calculating scoring metrics...",
        })
        ml_exec_result = await execute_in_sandbox(ml_script, files={file_name: file_base64})
        ml_stdout = ml_exec_result.get("stdout", "")
        ml_stderr = ml_exec_result.get("stderr", "")
        ml_output_files = ml_exec_result.get("output_files", {})

        # Parse metrics.json if generated
        metrics_dict = {}
        if "metrics.json" in ml_output_files:
            try:
                metrics_raw = base64.b64decode(ml_output_files["metrics.json"]).decode("utf-8")
                metrics_dict = json.loads(metrics_raw)
            except Exception:
                pass

        yield _sse_event("agent_step", {
            "agent": "critic",
            "agent_label": "ðŸ§ ML Modeler",
            "message": f"Model training complete. Accuracy: {metrics_dict.get('accuracy', 'N/A')}",
            "stdout": ml_stdout,
            "stderr": ml_stderr,
            "ml_metrics": metrics_dict,
        })

        # Step 5: Final Synthesis
        yield _sse_event("agent_start", {
            "agent": "supervisor",
            "agent_label": "ðŸ‘‘ Supervisor",
            "message": "Compiling data science dashboard and summary report...",
        })

        summary_report = await synthesize_final_response(
            original_prompt=user_prompt,
            plan_summary=f"EDA and Machine Learning modeling on {file_name}",
            research_result=f"EDA Profiling Results:\n{eda_stdout}",
            code_result=f"ML Training Output:\n{ml_stdout}",
            audit_result=f"Model Metrics:\n{json.dumps(metrics_dict, indent=2)}",
            gemini_api_key=gemini_api_key,
        )

        yield _sse_event("agent_done", {
            "agent": "supervisor",
            "agent_label": "ðŸ‘‘ Supervisor",
            "message": "Dashboard compiled successfully!",
            "final_response": summary_report,
            "simple_response": False,
            "eda_logs": eda_stdout,
            "eda_stderr": eda_stderr,
            "eda_exit_code": eda_exec_result.get("exit_code"),
            "eda_script": eda_script,
            "plot_script": plot_script,
            "ml_script": ml_script,
            "visualizations": output_files,
            "ml_metrics": metrics_dict,
        })
        return

    # -------------------------------------------------------------------------
    # Path B: Standard Coding Pipeline
    # -------------------------------------------------------------------------
    yield _sse_event("agent_start", {
        "agent": "supervisor",
        "agent_label": "ðŸ‘‘ Supervisor",
        "message": "Analyzing your request and creating an execution plan...",
    })

    plan = await evaluate_request(user_prompt, gemini_api_key)

    if not plan.get("is_complex"):
        logger.info("[Orchestrator] Request is simple â€” skipping multi-agent pipeline.")
        yield _sse_event("agent_done", {
            "agent": "supervisor",
            "agent_label": "ðŸ‘‘ Supervisor",
            "message": "Simple request â€” responding directly.",
            "simple_response": True,
        })
        return

    steps = plan.get("steps", [])
    plan_summary = plan.get("plan_summary", "Multi-agent orchestration workflow")

    yield _sse_event("agent_step", {
        "agent": "supervisor",
        "agent_label": "ðŸ‘‘ Supervisor",
        "message": f"Plan ready: {plan_summary}. Dispatching {len(steps)} specialist agents...",
    })

    research_result = ""
    code_result = ""
    audit_result = ""

    for step in steps:
        role = step.get("role", "")
        task = step.get("task", "")

        if role == "researcher":
            yield _sse_event("agent_start", {
                "agent": "researcher",
                "agent_label": "ðŸ” Researcher",
                "message": f"Gathering technical docs and best practices: {task[:80]}...",
            })
            research_result = await run_research(task, user_prompt, gemini_api_key)
            yield _sse_event("agent_step", {
                "agent": "researcher",
                "agent_label": "ðŸ” Researcher",
                "message": "Research complete. Handing off to Coder Agent.",
            })

        elif role == "coder":
            yield _sse_event("agent_start", {
                "agent": "coder",
                "agent_label": "ðŸ’» Coder",
                "message": f"Writing production-grade code: {task[:80]}...",
            })
            code_result = await run_coding(task, research_result, user_prompt, gemini_api_key)
            yield _sse_event("agent_step", {
                "agent": "coder",
                "agent_label": "ðŸ’» Coder",
                "message": "Code generation complete. Handing off to Critic Agent.",
            })

        elif role == "critic":
            yield _sse_event("agent_start", {
                "agent": "critic",
                "agent_label": "ðŸ§ Critic",
                "message": f"Auditing for security & correctness: {task[:80]}...",
            })
            audit_result = await run_audit(task, code_result, user_prompt, gemini_api_key)
            yield _sse_event("agent_step", {
                "agent": "critic",
                "agent_label": "ðŸ§ Critic",
                "message": "Audit complete. Preparing final synthesis.",
            })

    # Final Synthesis
    yield _sse_event("agent_start", {
        "agent": "supervisor",
        "agent_label": "ðŸ‘‘ Supervisor",
        "message": "All agents done. Synthesizing final response...",
    })

    final_response = await synthesize_final_response(
        original_prompt=user_prompt,
        plan_summary=plan_summary,
        research_result=research_result,
        code_result=code_result,
        audit_result=audit_result,
        gemini_api_key=gemini_api_key,
    )

    yield _sse_event("agent_done", {
        "agent": "supervisor",
        "agent_label": "ðŸ‘‘ Supervisor",
        "message": "Orchestration complete!",
        "final_response": final_response,
        "simple_response": False,
    })






