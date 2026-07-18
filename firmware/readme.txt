/--------------------------------------------------------------------------------------------------------\
|   Importing LEDController_V2 into Visual Studio Code [how-to]                                          |
\--------------------------------------------------------------------------------------------------------/

Prerequisites:
  - Visual Studio Code
  - ESP-IDF extension by Espressif Systems
  - ESP-IDF 5.4.0

How to import the project into Visual Studio Code:

  1. Open "LEDController_V2" folder in Visual Studio Code

  2. Open "ESP-IDF: Explorer" from the left-side panel and configure project:
    - Select Current Project Workspace Folder -> LEDController_V2
    - Select Current ESP-IDF Version -> ESP-IDF v5.4.0
    - Select Flash Method -> UART
    - Select Port to Use -> Port assigned to LEDController
    - Set Espressif Device Target -> esp32s3 -> ESP32-S3 chip (via ESP-PROG) / ESP32-S3 chip (via ESP-PROG-2)
    - Full Clean
    - Advanced -> Add .vscode subdirectory files
    
  3. Open "Explorer" from the left-side panel:
    - Delete "sdkconfig"
    - Rename "sdkconfig.default" to "sdkconfig"

  4. Build the project