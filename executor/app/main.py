import base64
import os
import shutil
import subprocess
import tempfile
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="Atlas Sandbox Executor")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ExecuteRequest(BaseModel):
    code: str
    files: dict[str, str] = {}  # filename -> base64_content


class ExecuteResponse(BaseModel):
    stdout: str
    stderr: str
    exit_code: int
    output_files: dict[str, str]  # filename -> base64_content


@app.post("/api/execute", response_model=ExecuteResponse)
async def execute_code(payload: ExecuteRequest):
    # Create an isolated temporary working directory
    with tempfile.TemporaryDirectory() as temp_dir:
        # Write any input files
        for filename, b64_content in payload.files.items():
            # Basic path traversal guard
            safe_name = os.path.basename(filename)
            file_path = os.path.join(temp_dir, safe_name)
            try:
                with open(file_path, "wb") as f:
                    f.write(base64.b64decode(b64_content))
            except Exception as e:
                raise HTTPException(
                    status_code=400,
                    detail=f"Failed to decode input file {filename}: {e}",
                )

        # Write the python script to run
        script_path = os.path.join(temp_dir, "main.py")
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(payload.code)

        # Run the Python script as a subprocess with a timeout limit
        try:
            result = subprocess.run(
                ["python", "main.py"],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                timeout=20,  # Strict timeout limit
            )
            stdout = result.stdout
            stderr = result.stderr
            exit_code = result.returncode
        except subprocess.TimeoutExpired as te:
            stdout = te.stdout or ""
            stderr = (te.stderr or "") + "\n[Execution Timeout Error: Code execution took longer than 20 seconds]"
            exit_code = -1

        # Scan the directory to collect all generated files
        output_files = {}
        # Ignore files we wrote initially
        initial_files = set(payload.files.keys()) | {"main.py"}

        for entry in os.scandir(temp_dir):
            if entry.is_file() and entry.name not in initial_files:
                try:
                    with open(entry.path, "rb") as f:
                        content = f.read()
                        output_files[entry.name] = base64.b64encode(content).decode("utf-8")
                except Exception as e:
                    stderr += f"\n[Warning: Failed to read output file {entry.name}: {e}]"

        return ExecuteResponse(
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            output_files=output_files,
        )


@app.get("/healthz")
async def health():
    return {"status": "healthy"}
