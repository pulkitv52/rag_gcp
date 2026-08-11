import os

app_dir = "/home/pulkitv52/rag_gcp/backend/app"

def process_file(file_path):
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()
    
    modified = False
    old_fallback = 'fallback_models = ["gemini/gemini-3.5-flash", "vertex_ai/gemini-3.5-flash", "vertex_ai/gemini-1.5-flash", "gemini/gemini-1.5-flash"]'
    new_fallback = 'fallback_models = ["gemini/gemini-3.5-flash", "vertex_ai/gemini-3.5-flash", "vertex_ai/gemini-2.5-flash", "gemini/gemini-2.5-flash"]'
    if old_fallback in content:
        content = content.replace(old_fallback, new_fallback)
        modified = True
        
    old_fallback_assistant = '"gemini/gemini-1.5-flash",'
    new_fallback_assistant = '"gemini/gemini-2.5-flash",'
    if old_fallback_assistant in content:
        content = content.replace(old_fallback_assistant, new_fallback_assistant)
        modified = True

    if modified:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"Updated: {file_path}")

for root, dirs, files in os.walk(app_dir):
    for file in files:
        if file.endswith(".py"):
            process_file(os.path.join(root, file))
