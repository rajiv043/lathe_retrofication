#include <MCUFRIEND_kbv.h>
#include <Adafruit_GFX.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_ADXL345_U.h>

// Pin definitions
const int ppPin1 = 18, dirPin1 = 42, ppPin2 = 19, dirPin2 = 46;
const int buttonPinX = 33, buttonPinZ = 37, sensorPin2 = 26, sensorPin3 = 30;

// Display setup
MCUFRIEND_kbv tft;
#define SCREEN_WIDTH 320
#define SCREEN_HEIGHT 240
float prevXValue = -1.0, prevZValue = -1.0;

// Accelerometer
Adafruit_ADXL345_Unified accel = Adafruit_ADXL345_Unified();
bool accelAvailable = false;

// Variables
volatile int pulseCount1 = 0, pulseCount2 = 0;
int count = 0;
bool onw = false;
unsigned long previousTime = 0;

void pulseISR1() { 
    // Simple counter update, avoid complex logic in ISRs
    pulseCount1 += (digitalRead(dirPin1) == HIGH) ? 1 : -1; 
}

void pulseISR2() { 
    pulseCount2 += (digitalRead(dirPin2) == HIGH) ? 1 : -1; 
}

void setup() {
    Serial.begin(9600);
    tft.begin(tft.readID());
    tft.setRotation(1);
    tft.fillScreen(TFT_WHITE);

    pinMode(ppPin1, INPUT); pinMode(dirPin1, INPUT);
    pinMode(ppPin2, INPUT); pinMode(dirPin2, INPUT);
    pinMode(buttonPinX, INPUT_PULLUP);
    pinMode(buttonPinZ, INPUT_PULLUP);
    pinMode(sensorPin2, INPUT); pinMode(sensorPin3, INPUT);

    accelAvailable = accel.begin();

    // Attach interrupts to count pulses (interrupts should be kept short)
    attachInterrupt(digitalPinToInterrupt(ppPin1), pulseISR1, RISING);
    attachInterrupt(digitalPinToInterrupt(ppPin2), pulseISR2, RISING);

    drawUI();
}

void drawUI() {
    tft.fillScreen(TFT_BLACK);
    tft.setTextColor(TFT_WHITE);
    tft.setTextSize(4);
    tft.setCursor(80, 10); tft.print("AXIS POSITIONS");
    tft.setCursor(40, 80); tft.print("X in mm:  ");
    tft.setCursor(40, 170); tft.print("Z in mm:  ");
}

void updateValue(float value, float &prevValue, int yPosition) {
    if (value != prevValue) {
        tft.setTextColor(TFT_WHITE, TFT_BLACK);
        tft.setTextSize(4);
        tft.setCursor(240, yPosition);
        tft.fillRect(240, yPosition, 100, 40, TFT_BLACK);
        tft.print(value, 2);
        prevValue = value;
    }
}

void handlePulseReset() {
    if (digitalRead(buttonPinX) == LOW) { 
        pulseCount1 = 0;  // Reset pulseCount1 when button is pressed
    }
    if (digitalRead(buttonPinZ) == LOW) { 
        pulseCount2 = 0;  // Reset pulseCount2 when button is pressed
    }
}

void handleObjectDetection() {
    if (digitalRead(sensorPin2) == LOW && !onw) { 
        count++; 
        onw = true;  // Set flag to prevent multiple counts on the same detection
    }
    if (digitalRead(sensorPin2) == HIGH) { 
        onw = false; // Reset flag when the pin goes HIGH again
    }
}

void handleObjectCount() {
    unsigned long currentTime = millis();

    // Print and update UI every 2 seconds
    if (currentTime - previousTime >= 2000) {
        // Read accelerometer data
        float accelX = 0.0, accelY = 0.0, accelZ = 0.0;
        if (accelAvailable) {
            sensors_event_t event;
            accel.getEvent(&event);
            accelX = event.acceleration.x;
            accelY = event.acceleration.y;
            accelZ = event.acceleration.z;
        }

        bool sensorPin3State = digitalRead(sensorPin3);

        // Print values to Serial Monitor
        Serial.print("Count: "); Serial.print(count);
        Serial.print(" | pulseCount1: "); Serial.print(pulseCount1);
        Serial.print(" | pulseCount2: "); Serial.print(pulseCount2);
        Serial.print(" | Accel(X,Y,Z): "); Serial.print(accelX, 2); Serial.print(", ");
        Serial.print(accelY, 2); Serial.print(", "); Serial.print(accelZ, 2);
        Serial.print(" | Sensor Pin 3: "); Serial.println(sensorPin3State ? "HIGH" : "LOW");

        // Update the display with results
        updateValue(pulseCount1 * 0.02, prevXValue, 80);
        updateValue(pulseCount2 * 0.02, prevZValue, 170);

        // Reset count after printing
        count = 0;
        previousTime = currentTime;
    }
}

void loop() {
    handlePulseReset();  // Reset pulse counts if button is pressed
    handleObjectDetection();  // Handle object detection and counting
    handleObjectCount();  // Handle periodic updates and sensor reading
}
