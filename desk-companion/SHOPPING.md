# Exact shopping cart (under $200)

Order these, then run the Mac software while you wait.

## Must-have

1. **Raspberry Pi 4 Model B (4GB)** — Amazon / PiShop / Adafruit  
2. **32GB microSD** (SanDisk Extreme or Samsung Pro Endurance)  
3. **Official Raspberry Pi 15W USB-C power supply**  
4. **3.5" or 5" HDMI IPS touch/non-touch display** (look for “HDMI Raspberry Pi screen”)  
5. **USB speakerphone** (e.g. cheap conference mic dongle) — simplest audio path  
6. **Momentary push button** (16–24mm arcade-style is satisfying)  
7. **Female–female jumper wires**  
8. **HDMI cable / adapter** if the screen doesn’t include one  

## Nice-to-have

- Small acrylic stand or phone stand to prop the screen  
- USB extension if the speakerphone is bulky  
- Spare SD card  

## Wiring (Pi button)

```
Button pin A  →  GPIO 17 (physical pin 11)
Button pin B  →  GND     (physical pin 9)
```

In `.env`: `PLATFORM=pi` and `PTT_GPIO=17`

## While you wait

On your Mac:

```bash
cd desk-companion
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # paste OPENAI_API_KEY
python -m companion.main
```

Hold **space** to talk.
