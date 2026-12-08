"""Configuration constants and unified airport geometry for SKYSAFE ATC."""

from __future__ import annotations

AIRPORT_NAME: str = "SkySafe International (KSKY)"
AIRPORT_CODE: str = "KSKY"

# Priority levels (lower number = higher priority in min-heap)
PRIORITY_EMERGENCY: int = 1
PRIORITY_LOW_FUEL: int = 2
PRIORITY_NORMAL: int = 3

PRIORITY_LEVELS: dict[int, str] = {
    PRIORITY_EMERGENCY: "Emergency",
    PRIORITY_LOW_FUEL: "Low Fuel",
    PRIORITY_NORMAL: "Normal",
}

# Flight statuses
STATUS_SCHEDULED: str = "Scheduled"
STATUS_WAITING_LANDING: str = "Waiting Landing"
STATUS_LANDING: str = "Landing"
STATUS_LANDED_AT_STAND: str = "Landed/At Stand"
STATUS_WAITING_DEPARTURE: str = "Waiting Departure"
STATUS_TAKING_OFF: str = "Taking Off"
STATUS_DEPARTED: str = "Departed"
STATUS_CRASHED: str = "Crashed"
STATUS_DIVERTED: str = "Diverted"

EMERGENCY_DEADLINE_TICKS: int = 100
TERMINAL_CAPACITY: int = 8

FLIGHT_STATUSES: list[str] = [
    STATUS_SCHEDULED,
    STATUS_WAITING_LANDING,
    STATUS_LANDING,
    STATUS_LANDED_AT_STAND,
    STATUS_WAITING_DEPARTURE,
    STATUS_TAKING_OFF,
    STATUS_DEPARTED,
    STATUS_CRASHED,
    STATUS_DIVERTED,
]

# Continuous movement state machine phases
PHASE_OUTSIDE_RADAR: str = "OUTSIDE_RADAR"
PHASE_INBOUND_APPROACH: str = "INBOUND_APPROACH"
PHASE_HOLDING: str = "HOLDING"
PHASE_FINAL_APPROACH: str = "FINAL_APPROACH"
PHASE_LANDING_ROLL: str = "LANDING_ROLL"
PHASE_RUNWAY_EXIT: str = "RUNWAY_EXIT"
PHASE_TAXI_TO_STAND: str = "TAXI_TO_STAND"
PHASE_AT_STAND: str = "AT_STAND"
PHASE_PUSHBACK: str = "PUSHBACK"
PHASE_TAXI_TO_QUEUE: str = "TAXI_TO_QUEUE"
PHASE_QUEUED_FOR_DEPARTURE: str = "QUEUED_FOR_DEPARTURE"
PHASE_TAXI_TO_RUNWAY: str = "TAXI_TO_RUNWAY"
PHASE_HOLDING_SHORT: str = "HOLDING_SHORT"
PHASE_LINE_UP: str = "LINE_UP"
PHASE_TAKEOFF_ROLL: str = "TAKEOFF_ROLL"
PHASE_CLIMB_OUT: str = "CLIMB_OUT"

MOVEMENT_PHASES: list[str] = [
    PHASE_OUTSIDE_RADAR,
    PHASE_INBOUND_APPROACH,
    PHASE_HOLDING,
    PHASE_FINAL_APPROACH,
    PHASE_LANDING_ROLL,
    PHASE_RUNWAY_EXIT,
    PHASE_TAXI_TO_STAND,
    PHASE_AT_STAND,
    PHASE_PUSHBACK,
    PHASE_TAXI_TO_QUEUE,
    PHASE_QUEUED_FOR_DEPARTURE,
    PHASE_TAXI_TO_RUNWAY,
    PHASE_HOLDING_SHORT,
    PHASE_LINE_UP,
    PHASE_TAKEOFF_ROLL,
    PHASE_CLIMB_OUT,
]

# Runway statuses (granular lifecycle)
RUNWAY_AVAILABLE: str = "Available"
RUNWAY_RESERVED: str = "Reserved"
RUNWAY_TAXIING: str = "Aircraft taxiing towards runway"
RUNWAY_HOLDING_SHORT: str = "Holding short"
RUNWAY_LINE_UP: str = "Lining up"
RUNWAY_OCCUPIED: str = "Occupied"
RUNWAY_LANDING_ROLL: str = "Landing roll"
RUNWAY_TAKEOFF_ROLL: str = "Takeoff roll"
RUNWAY_CLEARING: str = "Clearing runway"
RUNWAY_CLOSED: str = "Temporarily Closed"

RUNWAY_STATUSES: list[str] = [
    RUNWAY_AVAILABLE,
    RUNWAY_RESERVED,
    RUNWAY_TAXIING,
    RUNWAY_HOLDING_SHORT,
    RUNWAY_LINE_UP,
    RUNWAY_OCCUPIED,
    RUNWAY_LANDING_ROLL,
    RUNWAY_TAKEOFF_ROLL,
    RUNWAY_CLEARING,
    RUNWAY_CLOSED,
]

RUNWAY_PHYSICALLY_OCCUPIED_STATUSES: frozenset[str] = frozenset({
    RUNWAY_OCCUPIED,
    RUNWAY_LANDING_ROLL,
    RUNWAY_TAKEOFF_ROLL,
    RUNWAY_CLEARING,
    RUNWAY_LINE_UP,
})

RUNWAY_RESERVED_STATUSES: frozenset[str] = frozenset({
    RUNWAY_RESERVED,
    RUNWAY_TAXIING,
    RUNWAY_HOLDING_SHORT,
})

# Emergency categories
EMERGENCY_MEDICAL: str = "Medical"
EMERGENCY_TECHNICAL: str = "Technical"
EMERGENCY_LOW_FUEL: str = "Low Fuel"

EMERGENCY_CATEGORIES: list[str] = [
    EMERGENCY_MEDICAL,
    EMERGENCY_TECHNICAL,
    EMERGENCY_LOW_FUEL,
]

TECHNICAL_FAULTS: list[str] = [
    "Engine Fault",
    "Landing Gear Fault",
    "Navigation System Fault",
    "Communication System Fault",
]

WEATHER_INFO: dict[str, str] = {
    "temp": "28°C",
    "condition": "Partly Cloudy",
    "wind": "NE 12 km/h",
}

# Flight directions
DIRECTION_ARRIVAL: str = "Arrival"
DIRECTION_DEPARTURE: str = "Departure"

FLIGHT_DIRECTIONS: list[str] = [
    DIRECTION_ARRIVAL,
    DIRECTION_DEPARTURE,
]

# SVG Radar viewBox dimensions
SVG_WIDTH: int = 1000
SVG_HEIGHT: int = 600

# Predefined SVG coordinates (0-1000 x 0-600 viewBox)
POSITIONS: dict[str, tuple[int, int]] = {
    # Outer approach & holds
    "OUTSIDE-N": (-70, 50),
    "OUTSIDE-S": (1070, 550),
    "APPROACH-N": (55, 85),
    "APPROACH-S": (945, 520),
    "HOLD-NORTH": (135, 125),
    "HOLD-SOUTH": (865, 480),
    # 4 Runways (starts, mids, ends, hold-shorts, exits)
    "RWY-09L-START": (220, 125),
    "RWY-09L-MID": (470, 125),
    "RWY-09L-END": (720, 125),
    "HOLD-SHORT-09L": (210, 160),
    "RWY-09L-EXIT": (765, 195),
    "RWY-09R-START": (250, 195),
    "RWY-09R-MID": (500, 195),
    "RWY-09R-END": (750, 195),
    "HOLD-SHORT-09R": (250, 225),
    "RWY-27L-START": (750, 445),
    "RWY-27L-MID": (500, 445),
    "RWY-27L-END": (250, 445),
    "HOLD-SHORT-27L": (750, 415),
    "RWY-27R-START": (780, 515),
    "RWY-27R-MID": (530, 515),
    "RWY-27R-END": (280, 515),
    "HOLD-SHORT-27R": (790, 480),
    "RWY-27R-EXIT": (235, 445),
    # North Taxiway-A (y=255)
    "TWY-A-W": (250, 255),
    "TWY-A-1": (290, 255),
    "TWY-A-2": (350, 255),
    "TWY-A-3": (410, 255),
    "TWY-A-4": (470, 255),
    "TWY-A-5": (530, 255),
    "TWY-A-6": (590, 255),
    "TWY-A-7": (650, 255),
    "TWY-A-8": (710, 255),
    "TWY-A-E": (750, 255),
    "TAXIWAY-A": (500, 255),
    # South Taxiway-B (y=385)
    "TWY-B-W": (250, 385),
    "TWY-B-1": (290, 385),
    "TWY-B-2": (350, 385),
    "TWY-B-3": (410, 385),
    "TWY-B-4": (470, 385),
    "TWY-B-5": (530, 385),
    "TWY-B-6": (590, 385),
    "TWY-B-7": (650, 385),
    "TWY-B-8": (710, 385),
    "TWY-B-E": (750, 385),
    "TAXIWAY-B": (500, 385),
    # 8+4 Departure Queue & Overflow Slots
    "DEP-Q-1": (230, 385),
    "DEP-Q-2": (195, 385),
    "DEP-Q-3": (160, 385),
    "DEP-Q-4": (125, 385),
    "DEP-Q-5": (90, 385),
    "DEP-Q-6": (55, 385),
    "DEP-Q-7": (55, 345),
    "DEP-Q-8": (55, 305),
    "DEP-OVERFLOW-1": (55, 265),
    "DEP-OVERFLOW-2": (95, 265),
    "DEP-OVERFLOW-3": (135, 265),
    "DEP-OVERFLOW-4": (175, 265),
    "DEP-HOLD-1": (230, 385),
    "DEP-HOLD-2": (230, 255),
    # 8 Parking Stands (y=328, clear of TERMINAL-A concourse at y=274..298)
    "STAND-1": (290, 328),
    "STAND-2": (350, 328),
    "STAND-3": (410, 328),
    "STAND-4": (470, 328),
    "STAND-5": (530, 328),
    "STAND-6": (590, 328),
    "STAND-7": (650, 328),
    "STAND-8": (710, 328),
    "AIRBORNE-OUT": (1070, 60),
}

STAND_POSITIONS: list[str] = [
    "STAND-1",
    "STAND-2",
    "STAND-3",
    "STAND-4",
    "STAND-5",
    "STAND-6",
    "STAND-7",
    "STAND-8",
]

DEP_QUEUE_SLOTS: list[str] = [
    "DEP-Q-1",
    "DEP-Q-2",
    "DEP-Q-3",
    "DEP-Q-4",
    "DEP-Q-5",
    "DEP-Q-6",
    "DEP-Q-7",
    "DEP-Q-8",
    "DEP-OVERFLOW-1",
    "DEP-OVERFLOW-2",
    "DEP-OVERFLOW-3",
    "DEP-OVERFLOW-4",
]


def get_departure_slot_coords(index: int) -> tuple[int, int]:
    """Return (x, y) SVG coordinates for a 0-based departure queue slot index."""
    if 0 <= index < len(DEP_QUEUE_SLOTS):
        return POSITIONS[DEP_QUEUE_SLOTS[index]]
    extra = max(0, index - len(DEP_QUEUE_SLOTS))
    return (55 + (extra % 4) * 40, 235 - 25 * (extra // 4))

RUNWAY_IDS: list[str] = ["RWY-09L", "RWY-09R", "RWY-27L", "RWY-27R"]

RUNWAY_HEADINGS: dict[str, float] = {
    "RWY-09L": 90.0,
    "RWY-09R": 90.0,
    "RWY-27L": 270.0,
    "RWY-27R": 270.0,
}

RUNWAY_HOLD_SHORT: dict[str, str] = {
    "RWY-09L": "HOLD-SHORT-09L",
    "RWY-09R": "HOLD-SHORT-09R",
    "RWY-27L": "HOLD-SHORT-27L",
    "RWY-27R": "HOLD-SHORT-27R",
}

RUNWAY_EXIT_NODE: dict[str, str] = {
    "RWY-09L": "RWY-09L-EXIT",
    "RWY-09R": "RWY-09R-END",
    "RWY-27L": "RWY-27L-END",
    "RWY-27R": "RWY-27R-EXIT",
}

INBOUND_CORRIDORS: dict[str, list[tuple[int, int]]] = {
    "NORTH": [(-70, 50), (55, 85), (135, 125)],
    "SOUTH": [(1070, 550), (945, 520), (865, 480)],
}

FINAL_APPROACH_ROUTES: dict[str, list[tuple[int, int]]] = {
    "RWY-09L": [(135, 125), (180, 125), (220, 125)],
    "RWY-09R": [(135, 125), (175, 175), (215, 195), (250, 195)],
    "RWY-27L": [(865, 480), (820, 445), (785, 445), (750, 445)],
    "RWY-27R": [(865, 480), (825, 515), (780, 515)],
}

FINAL_APPROACH_BY_HOLD: dict[tuple[str, str], list[tuple[int, int]]] = {
    ("HOLD-NORTH", "RWY-09L"): [(135, 125), (180, 125), (220, 125)],
    ("HOLD-NORTH", "RWY-09R"): [(135, 125), (175, 175), (215, 195), (250, 195)],
    ("HOLD-NORTH", "RWY-27L"): [(135, 125), (470, 55), (865, 125), (900, 320), (820, 445), (750, 445)],
    ("HOLD-NORTH", "RWY-27R"): [(135, 125), (470, 55), (865, 125), (910, 340), (865, 480), (825, 515), (780, 515)],
    ("HOLD-SOUTH", "RWY-27L"): [(865, 480), (820, 445), (785, 445), (750, 445)],
    ("HOLD-SOUTH", "RWY-27R"): [(865, 480), (825, 515), (780, 515)],
    ("HOLD-SOUTH", "RWY-09L"): [(865, 480), (500, 565), (135, 515), (95, 300), (135, 125), (180, 125), (220, 125)],
    ("HOLD-SOUTH", "RWY-09R"): [(865, 480), (500, 565), (135, 515), (105, 310), (175, 195), (250, 195)],
}

CLIMB_OUT_ROUTES: dict[str, list[tuple[int, int]]] = {
    "RWY-09L": [(720, 125), (860, 100), (1070, 60)],
    "RWY-09R": [(750, 195), (890, 210), (1070, 235)],
    "RWY-27L": [(250, 445), (110, 430), (-70, 405)],
    "RWY-27R": [(280, 515), (130, 535), (-70, 560)],
}


def get_position_coords(position: str) -> tuple[int, int]:
    """Return (x, y) SVG coordinates for a named airport position."""
    if position not in POSITIONS:
        raise ValueError(f"Unknown airport position: {position!r}")
    return POSITIONS[position]


def get_final_approach_route(hold_pos: str, runway_id: str) -> list[tuple[int, int]]:
    """Return final approach waypoints from hold_pos to runway_id without crossing runways."""
    if (hold_pos, runway_id) in FINAL_APPROACH_BY_HOLD:
        return list(FINAL_APPROACH_BY_HOLD[(hold_pos, runway_id)])
    if runway_id in FINAL_APPROACH_ROUTES:
        return list(FINAL_APPROACH_ROUTES[runway_id])
    raise ValueError(f"Unknown runway_id for final approach: {runway_id!r}")
