from fastapi import FastAPI

app = FastAPI()


@app.get("/")
def root():
    return {"app": "devsecops-lab"}


@app.get("/health")
def health():
    return {"status": "ok"}
