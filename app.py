from flask import Flask, request, abort
from engine import Index, load, MODES

app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=32768, TRUSTED_HOSTS=["localhost", "127.0.0.1"])
index = Index(load())


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/info")
def info():
    return dict(
        count=len(index.items),
        repo=index.items[0]["repo"],
        model=index.name,
        modes=MODES,
    )


@app.post("/search")
def search():
    d = request.json
    if (
        not isinstance(d, dict)
        or not isinstance(d.get("q"), str)
        or not 2 <= len(d["q"].strip()) <= 6000
        or d.get("mode") not in MODES
    ):
        abort(400)
    return index.search(d["q"], d["mode"])


if __name__ == "__main__":
    app.run(port=5051)
