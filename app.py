from flask import Flask
from apscheduler.schedulers.background import BackgroundScheduler

from src.files.file_routes import file_bp, file_service
from src.admin.admin_routes import admin_bp


app = Flask(__name__)

# Regjistrimi i routes per menaxhimin e fajllave
app.register_blueprint(file_bp, url_prefix="/files")

# Regjistrimi i routes per panelin administrativ
app.register_blueprint(admin_bp, url_prefix="/admin")


@app.route("/")
def home():
    return "DFSS - Distributed File Storage System"


if __name__ == "__main__":

    # Krijimi i scheduler-it
    scheduler = BackgroundScheduler()

    # Kontrollimi automatik i afatit cdo ore
    scheduler.add_job(
        func=file_service.check_retention,
        trigger="interval",
        hours=1,
        id="retention_check",
        replace_existing=True
    )

    scheduler.start()

    print("Kontrolli automatik i afatit eshte aktiv.")

    try:
        app.run(debug=True, use_reloader=False)
    finally:
        scheduler.shutdown()