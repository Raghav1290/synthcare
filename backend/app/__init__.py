from flask import Flask
from flask_cors import CORS

from config import config
from .blueprints.patients import patients_bp
from .blueprints.llm_routes import llm_bp


def create_app(config_name: str = "default") -> Flask:
    app = Flask(__name__)
    app.config.from_object(config[config_name])

    CORS(app)

    app.register_blueprint(patients_bp)
    app.register_blueprint(llm_bp)

    @app.get("/health")
    def health():
        return {"status": "ok", "fhir_base": app.config["FHIR_BASE_URL"]}

    return app
