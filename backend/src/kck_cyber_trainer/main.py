import uvicorn
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def read_root():
    return {"status": "ok"}


def main():
    uvicorn.run("kck_cyber_trainer.main:app", host="127.0.0.1", port=8000, reload=True)


if __name__ == "__main__":
    main()
