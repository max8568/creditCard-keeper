from backend.server import api

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(api, host="127.0.0.1", port=8765, access_log=False, log_config=None)
