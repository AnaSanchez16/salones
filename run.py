import os

from salones import create_app

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    print(f"\n  App de salones lista en  http://localhost:{port}\n")
    app.run(host="0.0.0.0", port=port, debug=False)
