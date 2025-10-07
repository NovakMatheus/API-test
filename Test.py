import os
import struct
import hashlib
import hmac
import base64
import secrets
import requests
import pyperclip
import json

CONFIG_FILE = "config.json"

def fetch_universe_id(place_id):
    url = f"https://apis.roblox.com/universes/v1/places/{place_id}/universe"
    try:
        res = requests.get(url, timeout=10)
        if res.status_code == 200:
            data = res.json()
            if "universeId" in data:
                return data["universeId"]
    except Exception as e:
        pass
    return None

def load_config():
    if not os.path.exists(CONFIG_FILE):
        default_config = {
            "SECRET_KEY": "e4Yn8ckbCJtw2sv7qmbg",
            "PLACE_ID": 0,
            "UNIVERSE_ID": 0,
            "CALLEE_ID": 977379634,
            "CALLER_ID": 3466368393,
            "COOKIE": ""
        }
        with open(CONFIG_FILE, "w") as f:
            json.dump(default_config, f, indent=4)
        exit()
    with open(CONFIG_FILE, "r") as f:
        config = json.load(f)
    # Auto-fetch universe id if missing or 0
    if not config.get("UNIVERSE_ID") or config["UNIVERSE_ID"] == 0:
        place_id = config.get("PLACE_ID")
        print(f"Attempting to fetch universe ID for place {place_id}...")
        universe_id = fetch_universe_id(place_id)
        if universe_id:
            print(f"Found universe ID: {universe_id}")
            config["UNIVERSE_ID"] = universe_id  # Only set in memory, do not write to file
        else:
            print("Could not fetch universe ID automatically.")
            while True:
                try:
                    universe_id = int(input("Please enter the universe ID manually: ").strip())
                    if universe_id > 0:
                        config["UNIVERSE_ID"] = universe_id  # Only set in memory
                        break
                except Exception:
                    pass
                print("Invalid universe ID. Please try again.")
    return config

config = load_config()
SECRET_KEY = config["SECRET_KEY"].encode() if isinstance(config["SECRET_KEY"], str) else config["SECRET_KEY"]
PLACE_ID = config["PLACE_ID"]
UNIVERSE_ID = config["UNIVERSE_ID"]
CALLEE_ID = config["CALLEE_ID"]
CALLER_ID = config["CALLER_ID"]
COOKIE = config["COOKIE"]

ROBLOX_CALL_LINK = "https://apis.roblox.com/call/v1/invite-to-call"
ROBLOX_USER_LINK = "https://users.roblox.com/v1/users/"
ROBLOX_RESERVED_JOIN_LINK = "https://gamejoin.roblox.com/v1/join-reserved-game"

def generate_uuid_v4():
    b = bytearray(os.urandom(16))
    b[6] = (b[6] & 0x0f) | 0x40
    b[8] = (b[8] & 0x3f) | 0x80
    return b

def formatBytesToServerId(b):
    time_low = struct.unpack('<I', b[0:4])[0]
    time_mid = struct.unpack('<H', b[4:6])[0]
    time_hi = struct.unpack('<H', b[6:8])[0]
    clock_seq = b[8:10].hex()
    node = b[10:16].hex()
    return f"{time_low:08x}-{time_mid:04x}-{time_hi:04x}-{clock_seq}-{node}"

def pack_place_id(pid):
    return struct.pack('<Q', pid)

def createAccessCode():
    UUIDBytes = generate_uuid_v4()
    placeIdBytes = pack_place_id(PLACE_ID)
    fullBytes = bytes(UUIDBytes) + placeIdBytes
    signature = hmac.new(SECRET_KEY, fullBytes, hashlib.md5).digest()
    code = signature + fullBytes
    b64 = base64.b64encode(code).decode('utf-8')
    b64 = b64.replace('+', '-').replace('/', '_')
    padding_count = b64.count('=')
    b64 = b64.rstrip('=') + str(padding_count)
    return b64, formatBytesToServerId(bytes(UUIDBytes))

def getDisplayName(userId):
    link = f'{ROBLOX_USER_LINK}{userId}/'
    res = requests.get(link)
    return res.json()["displayName"]

def prompt_access_code():
    print("Would you like to generate a new access code or use a custom one?")
    print("1. Generate new access code")
    print("2. Enter custom access code")
    choice = input("Enter 1 or 2: ").strip()
    if choice == "1":
        access_code, unique_id = createAccessCode()
        print(f"Generated Access Code: {access_code}")
        return access_code, unique_id
    elif choice == "2":
        access_code = input("Enter your custom access code: ").strip()
        unique_id = input("Enter the unique server ID (leave blank to generate): ").strip()
        if not unique_id:
            unique_id = formatBytesToServerId(generate_uuid_v4())
        print(f"Using Custom Access Code: {access_code}")
        return access_code, unique_id
    else:
        print("Invalid choice. Exiting.")
        exit()

def startReservedServer():
    session = requests.Session()
    session.cookies['.ROBLOSECURITY'] = COOKIE
    session.headers.update({
        'User-Agent': 'Roblox/WinInet',
        'Referer': 'https://www.roblox.com',
    })

    print("Requesting CSRF token...")
    csrf = session.post("https://auth.roblox.com/v1/authentication-ticket")
    csrf_token = csrf.headers.get("x-csrf-token")

    if not csrf_token:
        print("Failed to fetch CSRF token.")
        exit()

    session.headers.update({
        "X-CSRF-TOKEN": csrf_token,
        "content-type": "application/json"
    })

    CALLEE_NAME = getDisplayName(CALLEE_ID)
    CALLER_DISPLAY = getDisplayName(CALLEE_ID)
    ACCESS_CODE, UNIQUE_ID = prompt_access_code()
    GAME_JOIN_ATTEMPT_ID = formatBytesToServerId(generate_uuid_v4())

    print("Access code and unique ID ready.")

    session.cookies.set("GuestData", f'UserID=-{CALLER_ID}')
    session.cookies.set("RBXAppDeviceIdentifier", "AppDeviceIdentifier=ROBLOX UWP")
    session.cookies.set("RBXEventTrackerV2", "CreateDate=07/12/2025 13:17:40&rbxid=396631754&browserid=176252187161")
    session.cookies.set("rbx-ip2", "rbx-ip2")

    session.headers['Referer'] = f'https://www.roblox.com/games/{PLACE_ID}/'
    session.headers['Origin'] = 'https://www.roblox.com'

    print("Sending invite-to-call request...")
    callRes = session.post(ROBLOX_CALL_LINK, json={
        'calleeCombinedName': CALLEE_NAME,
        'calleeId': CALLEE_ID,
        'callerCombinedName': CALLER_DISPLAY,
        'callerId': CALLER_ID,
        'callerUniqueIdentifier': UNIQUE_ID,
        'camEnabled': False,
        'instanceId': '',
        'muted': True,
        'placeId': PLACE_ID,
        'reservedServerAccessCode': ACCESS_CODE,
        'universeId': UNIVERSE_ID
    })
    print(f"Invite-to-call status: {callRes.status_code}")

    if callRes.status_code not in (200, 500):
        print("Method 64 is not possible because Roblox Connect is not enabled for this experience.")
        cont = input("Do you want to continue anyway? (y/N): ").strip().lower()
        if cont != "y":
            print("Exiting.")
            exit()

    print("Sending join-reserved-game request...")
    joinRes = session.post(ROBLOX_RESERVED_JOIN_LINK, json={
        'placeId': PLACE_ID,
        'accessCode': ACCESS_CODE,
        'gameJoinAttemptId': GAME_JOIN_ATTEMPT_ID,
        'isTeleport': False,
        'isImmersiveAdsTeleport': False
    })
    print(f"Join-reserved-game status: {joinRes.status_code}")

    joinData = joinRes.text
    pyperclip.copy(joinData)
    print("Join data copied to clipboard.")

if __name__ == "__main__":
    startReservedServer()