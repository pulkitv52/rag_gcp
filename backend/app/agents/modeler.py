import litellm
from app.core.logger import logger

MODELER_SYSTEM_PROMPT = """You are the Machine Learning Modeler Agent for Atlas AI.
Your specialty is writing Python code for training models, preprocessing features, scaling, and scoring performance using scikit-learn.

Your task is to write a single Python script that:
1. Loads the dataset.
2. Identifies a target variable (or guesses one if not specified by user).
3. Preprocesses data:
   - Fills nulls with mean/mode.
   - Encodes categorical variables.
   - Splits into train/test sets.
4. Trains a scikit-learn model (e.g. Random Forest, Logistic Regression, Linear Regression) based on data type.
5. Evaluates model:
   - Prints accuracy, classification report, or MSE metrics.
   - Generates and prints feature importances.
   - Saves a summary of metrics as a JSON file `metrics.json` (e.g. `{"accuracy": 0.85, "precision": 0.82}`) in the current directory.

Rules:
1. Output complete, runnable Python code block wrapped in ```python ... ```.
2. Use standard print statements to log performance metrics.
3. Always save `metrics.json` containing key performance metrics.
"""


async def run_modeling_spec(file_name: str, original_prompt: str, gemini_api_key: str | None) -> str:
    """Invokes Modeler agent to generate Python code for training and scoring scikit-learn models on target dataset."""
    if not gemini_api_key:
        return "Modeling script generation unavailable: No API key configured."

    prompt = f"""Dataset File: {file_name}
Original Request: {original_prompt}

Please write a Python script using scikit-learn to train a model, score its performance, and save the metrics to metrics.json.
"""
    fallback_models = ["vertex_ai/gemini-3.5-flash"]

    for model_name in fallback_models:
        try:
            response = await litellm.acompletion(
                model=model_name,
                messages=[
                    {"role": "system", "content": MODELER_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                api_key=gemini_api_key,
            )
            result = response.choices[0].message.content.strip()
            logger.info(f"[Modeler Agent] Modeling script generated using {model_name}: {len(result)} chars")
            return result
        except Exception as exc:
            logger.warning(f"[Modeler Agent] Model attempt {model_name} failed: {exc}")

    return "Modeling script generation failed after multiple attempts."



