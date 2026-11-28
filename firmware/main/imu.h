#pragma once

/* 50 Hz BMI270 sampling task: on a detected fall, vibrate, show the alert view and POST /fall. */
void imu_start(void);
