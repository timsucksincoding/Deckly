import time
import board
import digitalio
import rotaryio
import displayio
import terminalio
import usb_hid
import adafruit_displayio_ssd1306
from adafruit_display_text import label
from adafruit_hid.keyboard import Keyboard
from adafruit_hid.keycode import Keycode
from adafruit_hid.consumer_control import ConsumerControl
from adafruit_hid.consumer_control_code import ConsumerControlCode
from i2cdisplaybus import I2CDisplayBus

# oled label, top line name, type, what to send (same order as K1..K6)
actions = [
    ("Copy",  "Copy",         "keys",  (Keycode.CONTROL, Keycode.C)),
    ("Paste", "Paste",        "keys",  (Keycode.CONTROL, Keycode.V)),
    ("Undo",  "Undo",         "keys",  (Keycode.CONTROL, Keycode.Z)),
    ("Mute",  "Mute volume",  "media", ConsumerControlCode.MUTE),
    ("Play",  "Play / Pause", "media", ConsumerControlCode.PLAY_PAUSE),
    ("Shot",  "Screenshot",   "keys",  (Keycode.GUI, Keycode.SHIFT, Keycode.S)),
]

# D6/D7 are the TX/RX pads on the xiao but they work fine as normal gpio
key_pins = [board.D0, board.D1, board.D2, board.D3, board.D6, board.D10]
knob_a = board.D8
knob_b = board.D7
knob_push = board.D9

flip_knob = False      # True if clockwise moves the highlight backwards
banner_time = 1.2
bounce = 0.03          # these switches chatter, ignore changes inside 30ms


def make_pin(pin):
    p = digitalio.DigitalInOut(pin)
    p.direction = digitalio.Direction.INPUT
    p.pull = digitalio.Pull.UP
    return p


buttons = [make_pin(p) for p in key_pins]
buttons.append(make_pin(knob_push))
knob_index = len(buttons) - 1

# EC11 gives 4 pulses per click
knob = rotaryio.IncrementalEncoder(knob_a, knob_b, divisor=4)

kbd = Keyboard(usb_hid.devices)
media = ConsumerControl(usb_hid.devices)

oled = None
header = None
cells = []
try:
    displayio.release_displays()
    bus = I2CDisplayBus(board.I2C(), device_address=0x3C)
    oled = adafruit_displayio_ssd1306.SSD1306(bus, width=128, height=64)
except Exception as e:
    print("oled problem:", e)

if oled:
    group = displayio.Group()
    oled.root_group = group
    header = label.Label(terminalio.FONT, text="", anchor_point=(0, 0), anchored_position=(1, 0))
    group.append(header)
    # 3 cells across, 7 chars * 6px = 42px each. rows at y=31 and y=55
    for i in range(len(actions)):
        name = actions[i][0][:7]
        pad = 7 - len(name)
        name = " " * (pad // 2) + name + " " * (pad - pad // 2)
        c = label.Label(terminalio.FONT, text=name, padding_top=3, padding_bottom=3,
                        anchor_point=(0.5, 0.5),
                        anchored_position=(21 + 43 * (i % 3), 31 + 24 * (i // 3)))
        cells.append(c)
        group.append(c)

selected = 0
banner = None
banner_until = 0


def draw():
    if not oled:
        return
    for i in range(len(cells)):
        if i == selected:
            cells[i].color = 0x000000
            cells[i].background_color = 0xFFFFFF
        else:
            cells[i].color = 0xFFFFFF
            cells[i].background_color = None
    if banner:
        header.text = "Sent: " + banner
    else:
        header.text = "> " + actions[selected][1]


def fire(n):
    kind = actions[n][2]
    what = actions[n][3]
    try:
        if kind == "keys":
            kbd.press(*what)
            time.sleep(0.02)
            kbd.release_all()
        else:
            media.send(what)
    except OSError:
        # usb not ready (or host asleep), just skip it
        pass


last_click = knob.position
was_up = [True] * len(buttons)
changed_at = [0] * len(buttons)
draw()

while True:
    now = time.monotonic()
    redraw = False

    click = knob.position
    if click != last_click:
        step = click - last_click
        if flip_knob:
            step = -step
        selected = (selected + step) % len(actions)
        last_click = click
        redraw = True

    for i in range(len(buttons)):
        up = buttons[i].value
        if up == was_up[i] or now - changed_at[i] < bounce:
            continue
        was_up[i] = up
        changed_at[i] = now
        if up:
            continue
        if i != knob_index and i < len(actions):
            selected = i
        fire(selected)
        banner = actions[selected][1]
        banner_until = now + banner_time
        redraw = True

    if banner and now >= banner_until:
        banner = None
        redraw = True

    if redraw:
        draw()
    time.sleep(0.002)
