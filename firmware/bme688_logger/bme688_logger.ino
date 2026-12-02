#include <Adafruit_BME680.h>
#include <Wire.h>
#include <math.h>

namespace {
constexpr int kSdaPin = 8;
constexpr int kSclPin = 9;
constexpr uint8_t kBmeAddress = 0x77;
constexpr uint16_t kHeaterCelsius = 320;
constexpr uint16_t kHeaterMillis = 150;
constexpr unsigned long kPauseAfterReadingMs = 1000;

Adafruit_BME680 bme(&Wire);
unsigned long startMs = 0;
bool sensorReady = false;

bool initializeSensor() {
  if (!Wire.begin(kSdaPin, kSclPin)) {
    Serial.println("# ERROR: I2C bus initialization failed");
    return false;
  }

  if (!bme.begin(kBmeAddress)) {
    Serial.println("# ERROR: BME688 not found at 0x77");
    return false;
  }

  if (!bme.setTemperatureOversampling(BME680_OS_8X) ||
      !bme.setHumidityOversampling(BME680_OS_2X) ||
      !bme.setPressureOversampling(BME680_OS_4X) ||
      !bme.setIIRFilterSize(BME680_FILTER_SIZE_3) ||
      !bme.setGasHeater(kHeaterCelsius, kHeaterMillis)) {
    Serial.println("# ERROR: BME688 measurement configuration failed");
    return false;
  }

  return true;
}

bool readSensor() {
  // The Adafruit API can leave its previous fields intact when no new field arrives.
  bme.gas_resistance = 0;
  return bme.performReading() && bme.gas_resistance > 0 &&
         isfinite(bme.temperature) && isfinite(bme.humidity) &&
         bme.humidity >= 0 && bme.humidity <= 100 &&
         isfinite(bme.pressure) && bme.pressure > 0;
}
}  // namespace

void setup() {
  Serial.begin(115200);
  delay(2000);
  Serial.println("# START bme688_logger_v1");
}

void loop() {
  if (!sensorReady) {
    sensorReady = initializeSensor();
    if (!sensorReady) {
      delay(kPauseAfterReadingMs);
      return;
    }

    startMs = millis();
    Serial.println("elapsed_ms,temp_c,humidity_pct,pressure_hpa,gas_ohm");
  }

  if (!readSensor()) {
    Serial.print("# WARNING: invalid measurement at elapsed_ms=");
    Serial.println(millis() - startMs);
    delay(kPauseAfterReadingMs);
    return;
  }

  unsigned long elapsed = millis() - startMs;

  Serial.print(elapsed);
  Serial.print(",");
  Serial.print(bme.temperature, 3);
  Serial.print(",");
  Serial.print(bme.humidity, 3);
  Serial.print(",");
  Serial.print(bme.pressure / 100.0, 3);
  Serial.print(",");
  Serial.println(bme.gas_resistance);

  delay(kPauseAfterReadingMs);
}
