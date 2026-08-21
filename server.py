import uvicorn

if __name__ == "__main__":
    # Run the modular application
    uvicorn.run("src.main:app", host="0.0.0.0", port=8000)
