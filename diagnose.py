import json, subprocess, urllib.request

'''
https://youcanbuildthings.com/articles/why-is-ollama-so-slow/

ollama ps

100% GPU: good. All layers on GPU.
48%/52% CPU/GPU: bad. Half on CPU.
100% CPU: very bad. GPU not used at all

Because model weights in RAM are processed by the CPU, which is slower than model weights in VRAM bring processed by GPU.

'''

def diagnose(model: str):
    '''
    Model: llama3.2
    Speed: 14.8 tok/s

    NAME               ID              SIZE      PROCESSOR    CONTEXT    RUNNER      UNTIL              
    llama3.2:latest    a80c4f17acd5    2.6 GB    100% CPU     4096       llamacpp    4 minutes from now    

    '''
    body = json.dumps({"model": model, "prompt": "Hello", "stream": False}).encode()
    req = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req) as r:
        d = json.loads(r.read())

    tok_s = d["eval_count"] / d["eval_duration"] * 1e9

    print("\n")
    print(f"Model: {model}")
    print(f"Speed: {tok_s:.1f} tok/s")
    ps = subprocess.run(["ollama", "ps"], capture_output=True, text=True)
    print(f"\n{ps.stdout}")

if __name__ == "__main__":
    ''' Use this Python helper to read out the exact data you need from the Ollama API in one command: '''
    ''' python ./diagnose.py llama3.2 '''
    import sys
    diagnose(sys.argv[1])