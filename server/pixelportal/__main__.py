"""Run with ``python -m pixelportal`` (from the ``server`` folder or with it on PYTHONPATH).

Options (env vars):
  PIXELPORTAL_HOST   bind address (default 0.0.0.0 so phones on the LAN can open it)
  PIXELPORTAL_PORT   HTTP port (default 8080)
  PIXELPORTAL_MOCK   1 = fake switch + fake lights for development
  PIXELPORTAL_DATA   where config.json and uploads live (default ./data)
  PIXELPORTAL_SAFE   1 = start in safe mode (no power button or Alexa)
"""
import logging
import os

import uvicorn


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    from . import safety   # count this start; repeated failed starts -> safe mode
    if safety.begin():
        os.environ["PIXELPORTAL_SAFE"] = "1"
    os.environ["PIXELPORTAL_COUNTED"] = "1"
    uvicorn.run(
        "pixelportal.app:app",
        host=os.environ.get("PIXELPORTAL_HOST", "0.0.0.0"),
        port=int(os.environ.get("PIXELPORTAL_PORT", "8080")),
        log_level="info",
    )


if __name__ == "__main__":
    main()
