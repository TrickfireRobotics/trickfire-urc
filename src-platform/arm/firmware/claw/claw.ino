// Serial protocol (115200 baud, one command per line):
//   claw <-1.0..1.0>   continuous open(+)/close(-) speed
//   stop                immediate stop
//
// The claw also stops on its own if no "claw" command arrives for
// COMMAND_TIMEOUT_MS, so a dead ROS link or unplugged USB cable fails safe.

#include <Servo.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

Servo servo;

const byte PWM_PIN = 3;
const byte FEEDBACK_PIN = A0;

// Potentiometer feedback calibration: raw analogRead() value at each hard limit.
const int ADC_CLOSED = 0;
const int ADC_OPEN = 675;

const int STOP_US = 1500;
const int MIN_PULSE_OFFSET_US = 45;   // smallest offset that actually moves the claw
const int MAX_PULSE_OFFSET_US = 250;  // offset at full commanded speed

// Set to -1 if pulses above STOP_US make the feedback angle decrease.
const int INCREASING_PULSE_SIGN = 1;

const float DEADBAND = 0.02;  // |value| below this is treated as stop

const unsigned long COMMAND_TIMEOUT_MS = 500;
const unsigned long SAMPLE_MS = 10;
const unsigned long STALL_MS = 750;
const float STALL_PROGRESS_DEG = 2.0;

float commandedValue = 0;
unsigned long lastCommandMs = 0;

int direction = 0;  // +1 opening, -1 closing, 0 stopped
float previousAngleDeg = 0;
float travelSinceProgressDeg = 0;
unsigned long lastSampleMs = 0;
unsigned long lastProgressMs = 0;

float readAngleDeg() {
  int raw = constrain(analogRead(FEEDBACK_PIN), ADC_CLOSED, ADC_OPEN);
  return 360.0 * (raw - ADC_CLOSED) / (ADC_OPEN - ADC_CLOSED);
}

bool atLimit(int dir, float angleDeg) {
  return (dir > 0 && angleDeg >= 360.0) || (dir < 0 && angleDeg <= 0.0);
}

void stopMove() {
  servo.writeMicroseconds(STOP_US);
  direction = 0;
}

void handleCommand(char *line) {
  char *action = strtok(line, " \t");
  if (!action) return;

  if (strcmp(action, "stop") == 0) {
    commandedValue = 0;
    lastCommandMs = millis();
    Serial.println("Stopped");
    return;
  }

  char *amount = strtok(NULL, " \t");
  if (strcmp(action, "claw") != 0 || !amount || strtok(NULL, " \t")) {
    Serial.println("Use: claw <-1.0..1.0>, or stop");
    return;
  }

  char *end;
  float value = strtod(amount, &end);
  if (*end != '\0' || !isfinite(value)) {
    Serial.println("claw value must be a number");
    return;
  }

  commandedValue = constrain(value, -1.0, 1.0);
  lastCommandMs = millis();
}

void readCommands() {
  static char line[40];
  static byte length = 0;
  static bool overflow = false;

  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r') continue;

    if (c == '\n') {
      if (!overflow) {
        line[length] = '\0';
        handleCommand(line);
      } else {
        Serial.println("Command too long");
      }
      length = 0;
      overflow = false;
    } else if (length < sizeof(line) - 1) {
      line[length++] = c;
    } else {
      overflow = true;
    }
  }
}

void updateServo() {
  unsigned long now = millis();
  if (now - lastCommandMs > COMMAND_TIMEOUT_MS) {
    commandedValue = 0;
  }

  if (now - lastSampleMs < SAMPLE_MS) return;
  lastSampleMs = now;

  float angleDeg = readAngleDeg();
  float change = angleDeg - previousAngleDeg;
  previousAngleDeg = angleDeg;
  if (change > 180.0) change -= 360.0;
  if (change < -180.0) change += 360.0;

  int wantDirection = commandedValue > DEADBAND ? 1 : (commandedValue < -DEADBAND ? -1 : 0);
  if (wantDirection != direction) {
    direction = wantDirection;
    travelSinceProgressDeg = 0;
    lastProgressMs = now;
  }

  if (direction == 0 || atLimit(direction, angleDeg)) {
    stopMove();
    return;
  }

  // Movement in the commanded direction counts as progress; anything else risks a stall.
  travelSinceProgressDeg += direction * change;
  if (travelSinceProgressDeg >= STALL_PROGRESS_DEG) {
    travelSinceProgressDeg = 0;
    lastProgressMs = now;
  } else if (now - lastProgressMs >= STALL_MS) {
    stopMove();
    Serial.println("Stopped: no progress in commanded direction");
    return;
  }

  int offset = MIN_PULSE_OFFSET_US +
               (int)(fabs(commandedValue) * (MAX_PULSE_OFFSET_US - MIN_PULSE_OFFSET_US));
  servo.writeMicroseconds(STOP_US + INCREASING_PULSE_SIGN * direction * offset);
}

void setup() {
  Serial.begin(115200);
  servo.attach(PWM_PIN);
  stopMove();

  previousAngleDeg = readAngleDeg();
  lastCommandMs = millis();
  lastSampleMs = lastCommandMs;
  lastProgressMs = lastCommandMs;
}

void loop() {
  readCommands();
  updateServo();
}
