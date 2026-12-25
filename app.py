
from flask import Flask

from src.files.file_routes import file_bp

app = Flask(__name__)

# Regjistrimi i routes per menaxhimin e fajllave
app.register_blueprint(file_bp, url_prefix="/files")


@app.route("/")
def home():
    return "DFSS - Distributed File Storage System"


if __name__ == "__main__":
    app.run(debug=True)
