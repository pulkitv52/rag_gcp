import litellm
from app.core.logger import logger

ANALYST_SYSTEM_PROMPT = """You are the Data Analyst Agent for Atlas AI.
Your specialty is Exploratory Data Analysis (EDA) and writing Python code to profile datasets.

Your task is to write a single Python script that:
1. Loads a dataset (CSV or Excel) located at the path specified in the user's workspace.
2. Profiles the data:
   - Prints shape of dataset.
   - Prints column data types and null counts.
   - Calculates and prints correlation matrix of numeric columns.
   - Calculates basic statistical summary (describe).
3. Do NOT make up column names or assume layout; write code that inspects columns dynamically first.

Rules:
1. Always output complete, runnable Python code.
2. Use standard print statements to log output (so the user sees the output in the console).
3. Read the dataset path dynamically from the user's uploaded filename.
4. Output your response as a complete python block wrapped in ```python ... ```.
"""


async def run_analysis_spec(file_name: str, original_prompt: str, gemini_api_key: str | None) -> str:
    """Invokes Analyst agent to generate Python code for Exploratory Data Analysis (EDA) of target dataset."""
    if not gemini_api_key:
        return "EDA script generation unavailable: No API key configured."

    prompt = f"""Dataset File: {file_name}
Original Request: {original_prompt}

Please write a Python script using pandas to perform a detailed statistical analysis and print the profile of this dataset.
"""
    fallback_models = ["vertex_ai/gemini-3.5-flash"]

    for model_name in fallback_models:
        try:
            response = await litellm.acompletion(
                model=model_name,
                messages=[
                    {"role": "system", "content": ANALYST_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                api_key=gemini_api_key,
            )
            result = response.choices[0].message.content.strip()
            logger.info(f"[Analyst Agent] EDA script generated using {model_name}: {len(result)} chars")
            return result
        except Exception as exc:
            logger.warning(f"[Analyst Agent] Model attempt {model_name} failed: {exc}")

    return "EDA script generation failed after multiple attempts."



