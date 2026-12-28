"""Backward-compatible alias exporting ArduinoUnoController as SerialManager."""
from arduino_uno_controller import ArduinoStatus as ESP32Status, ArduinoUnoController as SerialManager

__all__ = ["SerialManager", "ESP32Status"]
