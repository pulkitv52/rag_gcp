import litellm
from app.core.logger import logger

VISUALIZER_SYSTEM_PROMPT = """You are the Visualization Agent for Atlas AI.
Your specialty is writing Python code to plot data distributions, correlation heatmaps, and ML results using seaborn and matplotlib.

Your task is to write a single Python script that:
1. Loads the dataset from the workspace.
2. Identifies key columns and creates clean, publication-quality plots:
   - Save a correlation matrix heatmap as `correlation_matrix.png` if there are numeric columns.
   - Save a distribution plot or pairplot of top variables as `distributions.png`.
   - Ensure labels are fully legible and the background layout matches modern dark/light themes.
3. Important: The code MUST save all figures as PNG files in the current working directory. Do NOT call `plt.show()`, only call `plt.savefig('filename.png')`.

Rules:
1. Output complete, runnable Python code block wrapped in ```python ... ```.
2. Ensure you import matplotlib.pyplot and seaborn.
3. Configure matplotlib to run in headless mode (use `matplotlib.use('Agg')` before importing pyplot) so it doesn't fail due to no display.
"""


async def run_plotting_spec(file_name: str, original_prompt: str, gemini_api_key: str | None) -> str:
    """Invokes Visualizer agent to generate Python code creating Seaborn/Matplotlib plots saved in the workspace."""
    if not gemini_api_key:
        return "Plotting script generation unavailable: No API key configured."

    prompt = f"""Dataset File: {file_name}
Original Request: {original_prompt}

Please write a Python script using matplotlib/seaborn to generate data visualizations and save them as PNGs.
"""
    fallback_models = ["vertex_ai/gemini-3.5-flash"]

    for model_name in fallback_models:
        try:
            response = await litellm.acompletion(
                model=model_name,
                messages=[
                    {"role": "system", "content": VISUALIZER_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                api_key=gemini_api_key,
            )
            result = response.choices[0].message.content.strip()
            logger.info(f"[Visualizer Agent] Plotting script generated using {model_name}: {len(result)} chars")
            return result
        except Exception as exc:
            logger.warning(f"[Visualizer Agent] Model attempt {model_name} failed: {exc}")

    return "Plotting script generation failed after multiple attempts."



