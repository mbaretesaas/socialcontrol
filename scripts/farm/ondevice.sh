#!/system/bin/sh

# Step 1: Open Chrome menu
input tap 1020 120
sleep 2

# Step 2: Dump UI
uiautomator dump --compressed /sdcard/ui_od3.xml

# Step 3: Find "Anadir a pantalla de inicio" bounds using grep and sed
LINE=$(grep -F 'A' /sdcard/ui_od3.xml | tr '\n' ' ')
# Check if "Anadir a pantalla de inicio" exists
grep -q 'A.adir a pantalla de inicio' /sdcard/ui_od3.xml
if [ $? -eq 0 ]; then
  # Extract bounds near the text
  # Get 500 chars before the match using grep context
  # Use sed to extract bounds
  BOUNDS=$(grep -o "\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]" /sdcard/ui_od3.xml | head -1)
  echo "BOUNDS=$BOUNDS"
fi
