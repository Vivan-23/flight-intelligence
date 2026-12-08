from dataclasses import dataclass
from typing import Dict, List, Tuple

@dataclass(frozen=True)
class Airport:
    icao: str
    name: str
    lat: float
    lon: float
    country: str = "IN"
    capacity_per_hour: int = 20
    timezone: str = "UTC"

@dataclass(frozen=True)
class Route:
    route_id: str
    origin: str
    destination: str
    distance_km: float
    min_daily: int = 1
    max_daily: int = 2

@dataclass(frozen=True)
class V6Config:
    traffic_multiplier: int = 1
    base_week_days: int = 7
    flights_per_route_default: int = 1
    cancellation_probability: float = 0.035
    delay_probability: float = 0.42
    max_delay_minutes: int = 240
    extra_flight_probability: float = 0.10
    weather_event_probability_per_day: float = 0.30
    operational_event_probability_per_day: float = 0.35
    disaster_probability_per_week: float = 0.10
    congestion_probability_per_airport_day: float = 0.18
    max_extra_flights_per_day: int = 12
    airport_capacity_buffer: float = 0.85
    min_turnaround_minutes: int = 45
    seed: int = 42

# India-first synthetic world: 45 domestic airports.
AIRPORT_ROWS = [
    ("VIDP","Delhi",28.5562,77.1000,24),
    ("VABB","Mumbai",19.0896,72.8656,24),
    ("VOBL","Bengaluru",13.1986,77.7066,22),
    ("VOHS","Hyderabad",17.2403,78.4294,20),
    ("VECC","Kolkata",22.6547,88.4467,18),
    ("VOMM","Chennai",12.9941,80.1709,20),
    ("VOTV","Thiruvananthapuram",8.4821,76.9201,12),
    ("VAAH","Ahmedabad",23.0772,72.6347,14),
    ("VIJP","Jaipur",26.8242,75.8122,12),
    ("VILK","Lucknow",26.7606,80.8893,12),
    ("VOML","Mangaluru",12.9613,74.8901,10),
    ("VOCI","Kochi",10.1520,76.4019,12),
    ("VOCL","Kozhikode",11.1368,75.9553,9),
    ("VOTR","Tiruchirappalli",10.7654,78.7097,8),
    ("VOGO","Goa",15.3808,73.8314,12),
    ("VAPO","Pune",18.5821,73.9197,14),
    ("VABO","Vadodara",22.3362,73.2263,8),
    ("VAID","Indore",22.7225,75.8011,10),
    ("VEBS","Bhubaneswar",20.2444,85.8178,10),
    ("VEPT","Patna",25.5913,85.0879,9),
    ("VEGT","Guwahati",26.1061,91.5859,10),
    ("VAAU","Aurangabad",19.8627,75.3981,7),
    ("VABM","Belagavi",15.8593,74.6183,7),
    ("VOBZ","Vijayawada",16.5304,80.7968,8),
    ("VOPC","Pondicherry",11.9680,79.8100,6),
    ("VIST","Satna",24.5623,80.8549,5),
    ("VISM","Shimla",31.0818,77.0680,5),
    ("VIBY","Bareilly",28.4221,79.4508,5),
    ("VIAR","Amritsar",31.7096,74.7973,8),
    ("VISR","Srinagar",33.9871,74.7742,7),
    ("VEGY","Gaya",24.7443,84.9512,6),
    ("VEDH","Darbhanga",26.1928,85.9169,6),
    ("VEPU","Purnea",25.7596,87.4100,4),
    ("VARP","Raipur",21.1804,81.7388,10),
    ("VABI","Bilaspur",21.9884,82.1110,5),
    ("VEAP","Ambikapur",22.993333,83.192778,4),
    ("VERC","Ranchi",23.3143,85.3217,9),
    ("VEDO","Deoghar",24.44567,86.7070,5),
    ("VEBN","Varanasi",25.45117,82.85867,10),
    ("VIAL","Prayagraj",25.4401,81.7339,7),
    ("VEJH","Jharsuguda",21.91483,84.04867,6),
    ("VEBD","Bagdogra",26.6812,88.3286,9),
    ("VEIM","Imphal",24.7600,93.8967,8),
    ("VEAT","Agartala",23.890667,91.239333,8),
    ("VOPB","Port Blair",11.6412,92.7297,8),
    # Network expansion: regional airports with point-to-point links
    # (appended so earlier route IDs stay stable).
    ("VOTP","Tirupati",13.6325,79.5433,7),
    ("VAJB","Jabalpur",23.1778,80.0520,6),
    ("VANP","Nagpur",21.0922,79.0472,12),
    ("VASU","Surat",21.1141,72.7418,8),
    ("VAUD","Udaipur",24.6177,73.8961,8),
    ("VIJO","Jodhpur",26.2511,73.0489,7),
    ("VIDN","Dehradun",30.1897,78.1803,8),
    ("VILH","Leh",34.1359,77.5465,6),
    ("VIJU","Jammu",32.6891,74.8374,8),
    ("VICG","Chandigarh",30.6735,76.7885,10),
    ("VAKP","Kolhapur",16.6647,74.2894,5),
    ("VOMD","Madurai",9.8345,78.0934,8),
    ("VOCB","Coimbatore",11.0300,77.0434,10),
    ("VAHB","Hubballi",15.3617,75.0849,6),
    ("VOVZ","Visakhapatnam",17.7212,83.2245,10),
    ("VEMN","Dibrugarh",27.4839,95.0169,6),
    ("VEBI","Shillong",25.7036,91.9787,5),
    ("VIGR","Gwalior",26.2933,78.2278,6),
]
# Links for the regional expansion: one hub plus nearby cities, both directions.
REGIONAL_LINKS = {
    "VOTP": ["VOHS", "VOBL"], "VAJB": ["VIDP", "VANP"], "VANP": ["VABB", "VOHS", "VECC"],
    "VASU": ["VIDP", "VOBL"], "VAUD": ["VIDP", "VAAH", "VABB"], "VIJO": ["VABB", "VIJP"],
    "VIDN": ["VIDP", "VILK"], "VILH": ["VIDP", "VISR"], "VIJU": ["VIDP", "VIAR"],
    "VICG": ["VIDP", "VABB", "VOBL"], "VAKP": ["VOBL", "VOHS"], "VOMD": ["VOMM", "VOBL"],
    "VOCB": ["VOMM", "VABB"], "VAHB": ["VOBL", "VABB"], "VOVZ": ["VOHS", "VECC", "VOMM"],
    "VEMN": ["VECC", "VEGT"], "VEBI": ["VECC", "VIDP"], "VIGR": ["VIDP", "VABB"],
}

AIRPORTS: Dict[str, Airport] = {
    icao: Airport(icao, name, lat, lon, "IN", cap)
    for icao, name, lat, lon, cap in AIRPORT_ROWS
}

# Optional destinations for explicitly requested long-distance simulation.
# Coordinates are airport reference points; these routes are outside the
# original India-focused training distribution and require model validation.
INTERNATIONAL_AIRPORT_ROWS = [
    ("OMDB", "Dubai International", 25.2532, 55.3657, "AE", "Asia/Dubai"),
    ("WSSS", "Singapore Changi", 1.3502, 103.9940, "SG", "Asia/Singapore"),
    ("EGLL", "London Heathrow", 51.4700, -0.4543, "GB", "Europe/London"),
    ("KJFK", "New York JFK", 40.6413, -73.7781, "US", "America/New_York"),
    ("OTHH", "Doha Hamad", 25.2731, 51.6081, "QA", "Asia/Qatar"),
    ("OMAA", "Abu Dhabi Zayed", 24.4330, 54.6511, "AE", "Asia/Dubai"),
    ("VTBS", "Bangkok Suvarnabhumi", 13.6900, 100.7501, "TH", "Asia/Bangkok"),
    ("VHHH", "Hong Kong International", 22.3080, 113.9185, "HK", "Asia/Hong_Kong"),
    ("RJTT", "Tokyo Haneda", 35.5494, 139.7798, "JP", "Asia/Tokyo"),
    ("YSSY", "Sydney Kingsford Smith", -33.9399, 151.1753, "AU", "Australia/Sydney"),
    ("LFPG", "Paris Charles de Gaulle", 49.0097, 2.5479, "FR", "Europe/Paris"),
    ("EDDF", "Frankfurt", 50.0379, 8.5622, "DE", "Europe/Berlin"),
    # Added network expansion (appended so earlier route IDs stay stable).
    ("OKKK", "Kuwait International", 29.2266, 47.9689, "KW", "Asia/Kuwait"),
    ("OEJN", "Jeddah King Abdulaziz", 21.6796, 39.1565, "SA", "Asia/Riyadh"),
    ("OERK", "Riyadh King Khalid", 24.9576, 46.6988, "SA", "Asia/Riyadh"),
    ("OOMS", "Muscat International", 23.5933, 58.2844, "OM", "Asia/Muscat"),
    ("OBBI", "Bahrain International", 26.2708, 50.6336, "BH", "Asia/Bahrain"),
    ("VCBI", "Colombo Bandaranaike", 7.1808, 79.8841, "LK", "Asia/Colombo"),
    ("VNKT", "Kathmandu Tribhuvan", 27.6966, 85.3591, "NP", "Asia/Kathmandu"),
    ("VGHS", "Dhaka Shahjalal", 23.8433, 90.3978, "BD", "Asia/Dhaka"),
    ("VRMM", "Male Velana", 4.1918, 73.5291, "MV", "Indian/Maldives"),
    ("WMKK", "Kuala Lumpur International", 2.7456, 101.7099, "MY", "Asia/Kuala_Lumpur"),
    ("WIII", "Jakarta Soekarno-Hatta", -6.1256, 106.6559, "ID", "Asia/Jakarta"),
    ("RKSI", "Seoul Incheon", 37.4602, 126.4407, "KR", "Asia/Seoul"),
    ("ZSPD", "Shanghai Pudong", 31.1443, 121.8083, "CN", "Asia/Shanghai"),
    ("EHAM", "Amsterdam Schiphol", 52.3105, 4.7683, "NL", "Europe/Amsterdam"),
    ("LTFM", "Istanbul", 41.2753, 28.7519, "TR", "Europe/Istanbul"),
    ("KSFO", "San Francisco", 37.6213, -122.3790, "US", "America/Los_Angeles"),
    ("CYYZ", "Toronto Pearson", 43.6777, -79.6248, "CA", "America/Toronto"),
    ("HKJK", "Nairobi Jomo Kenyatta", -1.3192, 36.9278, "KE", "Africa/Nairobi"),
]

# Added separately from the original schedule so existing checkpoint route
# identifiers and the saved world remain unchanged. New traffic-control flights
# can use these airports immediately after the worker reloads.
INTERNATIONAL_EXPANSION_ROWS = [
    ("EDDM", "Munich International", 48.3538, 11.7861, "DE", "Europe/Berlin"),
    ("LSZH", "Zurich Airport", 47.4647, 8.54917, "CH", "Europe/Zurich"),
    ("LIRF", "Rome Fiumicino", 41.8045, 12.2508, "IT", "Europe/Rome"),
    ("LEMD", "Madrid Barajas", 40.4936, -3.56676, "ES", "Europe/Madrid"),
    ("LPPT", "Lisbon Airport", 38.7813, -9.13592, "PT", "Europe/Lisbon"),
    ("LOWW", "Vienna International", 48.1103, 16.5697, "AT", "Europe/Vienna"),
    ("EBBR", "Brussels Airport", 50.5405, 4.2904, "BE", "Europe/Brussels"),
    ("EKCH", "Copenhagen Airport", 55.6179, 12.656, "DK", "Europe/Copenhagen"),
    ("ENGM", "Oslo Gardermoen", 60.1939, 11.1004, "NO", "Europe/Oslo"),
    ("ESSA", "Stockholm Arlanda", 59.6519, 17.9186, "SE", "Europe/Stockholm"),
    ("EFHK", "Helsinki Vantaa", 60.3172, 24.9633, "FI", "Europe/Helsinki"),
    ("HECA", "Cairo International", 30.1219, 31.4056, "EG", "Africa/Cairo"),
    ("HAAB", "Addis Ababa Bole", 8.97789, 38.7993, "ET", "Africa/Addis_Ababa"),
    ("FAOR", "Johannesburg OR Tambo", -26.13367, 28.24233, "ZA", "Africa/Johannesburg"),
    ("RJAA", "Tokyo Narita", 35.7647, 140.386, "JP", "Asia/Tokyo"),
    ("RPLL", "Manila Ninoy Aquino", 14.5086, 121.02, "PH", "Asia/Manila"),
    ("VVTS", "Ho Chi Minh City Tan Son Nhat", 10.8188, 106.652, "VN", "Asia/Ho_Chi_Minh"),
    ("VVNB", "Hanoi Noi Bai", 21.2212, 105.807, "VN", "Asia/Ho_Chi_Minh"),
    ("ZBAA", "Beijing Capital", 40.0801, 116.585, "CN", "Asia/Shanghai"),
    ("ZGGG", "Guangzhou Baiyun", 23.3924, 113.299, "CN", "Asia/Shanghai"),
    ("YMML", "Melbourne Airport", -37.6733, 144.843, "AU", "Australia/Melbourne"),
    ("NZAA", "Auckland Airport", -37.0081, 174.79201, "NZ", "Pacific/Auckland"),
    ("KORD", "Chicago O'Hare", 41.97694, -87.90815, "US", "America/Chicago"),
    ("KLAX", "Los Angeles International", 33.942496, -118.408049, "US", "America/Los_Angeles"),
    ("CYVR", "Vancouver International", 49.1939, -123.184, "CA", "America/Vancouver"),
    ("EPWA", "Warsaw Chopin", 52.1657, 20.9671, "PL", "Europe/Warsaw"),
    ("LKPR", "Prague Vaclav Havel", 50.1008, 14.26, "CZ", "Europe/Prague"),
    ("LGAV", "Athens International", 37.9364, 23.9445, "GR", "Europe/Athens"),
    ("FACT", "Cape Town International", -33.9648, 18.6017, "ZA", "Africa/Johannesburg"),
    ("GMMN", "Casablanca Mohammed V", 33.3675, -7.58997, "MA", "Africa/Casablanca"),
    ("DNMM", "Lagos Murtala Muhammed", 6.57737, 3.32116, "NG", "Africa/Lagos"),
    ("EIDW", "Dublin Airport", 53.4213, -6.27007, "IE", "Europe/Dublin"),
    ("EDDB", "Berlin Brandenburg", 52.36217, 13.50067, "DE", "Europe/Berlin"),
    ("LSGG", "Geneva Airport", 46.2381, 6.10895, "CH", "Europe/Zurich"),
    ("UUEE", "Moscow Sheremetyevo", 55.9726, 37.4146, "RU", "Europe/Moscow"),
    ("UAAA", "Almaty International", 43.3521, 77.0405, "KZ", "Asia/Almaty"),
    ("UBBB", "Baku Heydar Aliyev", 40.4675, 50.0467, "AZ", "Asia/Baku"),
    ("UGTB", "Tbilisi International", 41.6692, 44.9547, "GE", "Asia/Tbilisi"),
    ("OJAI", "Amman Queen Alia", 31.7226, 35.9932, "JO", "Asia/Amman"),
    ("FIMP", "Mauritius Sir Seewoosagur Ramgoolam", -20.4302, 57.6836, "MU", "Indian/Mauritius"),
    ("HTDA", "Dar es Salaam Julius Nyerere", -6.87811, 39.2026, "TZ", "Africa/Dar_es_Salaam"),
    ("RCTP", "Taipei Taoyuan", 25.0777, 121.233, "TW", "Asia/Taipei"),
    ("VYYY", "Yangon International", 16.9073, 96.1332, "MM", "Asia/Yangon"),
    ("VMMC", "Macau International", 22.1496, 113.592, "MO", "Asia/Macau"),
    ("RJBB", "Osaka Kansai", 34.4273, 135.244, "JP", "Asia/Tokyo"),
    ("YBBN", "Brisbane Airport", -27.3842, 153.117, "AU", "Australia/Brisbane"),
    ("YPPH", "Perth Airport", -31.9403, 115.967, "AU", "Australia/Perth"),
    ("KIAD", "Washington Dulles", 38.947456, -77.459929, "US", "America/New_York"),
    ("KSEA", "Seattle Tacoma", 47.449889, -122.311778, "US", "America/Los_Angeles"),
    ("CYUL", "Montreal Trudeau", 45.4706, -73.7408, "CA", "America/Toronto"),
    # Latin America: airport positions and local time zones from airportsdata.
    ("SBGR", "Sao Paulo Guarulhos", -23.43556, -46.47306, "BR", "America/Sao_Paulo"),
    ("SBGL", "Rio de Janeiro Galeao", -22.81, -43.25056, "BR", "America/Sao_Paulo"),
    ("SAEZ", "Buenos Aires Ezeiza", -34.8222, -58.5358, "AR", "America/Argentina/Buenos_Aires"),
    ("SCEL", "Santiago International", -33.393, -70.7858, "CL", "America/Santiago"),
    ("SKBO", "Bogota El Dorado", 4.70159, -74.1469, "CO", "America/Bogota"),
    ("SPJC", "Lima Jorge Chavez", -12.0219, -77.1143, "PE", "America/Lima"),
    ("SEQM", "Quito Mariscal Sucre", -0.12917, -78.3575, "EC", "America/Guayaquil"),
    ("MMMX", "Mexico City International", 19.4363, -99.0721, "MX", "America/Mexico_City"),
    ("MPTO", "Panama City Tocumen", 9.07136, -79.3835, "PA", "America/Panama"),
    ("SUMU", "Montevideo Carrasco", -34.8384, -56.0308, "UY", "America/Montevideo"),
]
# Original international airports keep their first hub (alternating VABB/VIDP);
# every airport below also gets these India links. Every international route
# has an Indian endpoint: no foreign-to-foreign services are simulated.
INTERNATIONAL_LINKS = {
    "OMDB": ["VOCI", "VOHS"], "WSSS": ["VOMM"], "EGLL": ["VOBL"],
    "KJFK": ["VABB"], "OTHH": ["VOCI"], "OMAA": ["VOCL"],
    "VTBS": ["VECC"], "VHHH": ["VOMM"], "RJTT": ["VIDP"],
    "YSSY": ["VOBL"], "LFPG": ["VIDP"], "EDDF": ["VOBL"],
    "OKKK": ["VOCI", "VABB"], "OEJN": ["VOHS", "VOCL"], "OERK": ["VIDP", "VOCI"],
    "OOMS": ["VOTV", "VOCI"], "OBBI": ["VOCI", "VOCL"], "VCBI": ["VOMM", "VOBL"],
    "VNKT": ["VIDP", "VECC"], "VGHS": ["VECC", "VIDP"], "VRMM": ["VOTV", "VOBL"],
    "WMKK": ["VOMM", "VOBL"], "WIII": ["VABB", "VIDP"], "RKSI": ["VIDP", "VABB"],
    "ZSPD": ["VIDP", "VABB"], "EHAM": ["VIDP", "VABB"], "LTFM": ["VIDP", "VABB"],
    "KSFO": ["VOBL", "VIDP"], "CYYZ": ["VIDP", "VABB"], "HKJK": ["VABB", "VIDP"],
}
ORIGINAL_INTERNATIONAL_COUNT = 12
for _code, _name, _lat, _lon, _country, _timezone in INTERNATIONAL_AIRPORT_ROWS + INTERNATIONAL_EXPANSION_ROWS:
    AIRPORTS[_code] = Airport(_code, _name, _lat, _lon, _country, 20, _timezone)

# Directed trunk + regional network. The scheduler uses these as recurring services.
ROUTE_PAIRS = [
    ("VIDP","VABB"),("VIDP","VOBL"),("VIDP","VOHS"),("VIDP","VECC"),
    ("VIDP","VOMM"),("VIDP","VAAH"),("VIDP","VIJP"),("VIDP","VILK"),
    ("VIDP","VEPT"),("VIDP","VEGT"),("VIDP","VIAR"),("VIDP","VISR"),
    ("VABB","VOBL"),("VABB","VOHS"),("VABB","VOMM"),("VABB","VOCI"),
    ("VABB","VOGO"),("VABB","VAPO"),("VABB","VAAH"),("VABB","VAID"),
    ("VOBL","VOHS"),("VOBL","VOMM"),("VOBL","VOCI"),("VOBL","VOGO"),
    ("VOBL","VOML"),("VOBL","VECC"),("VOBL","VOBZ"),
    ("VOHS","VOMM"),("VOHS","VOCI"),("VOHS","VECC"),("VOHS","VAAH"),
    ("VOMM","VOCI"),("VOMM","VOTV"),("VOMM","VECC"),("VOMM","VOGO"),
    ("VECC","VEBS"),("VECC","VEPT"),("VECC","VEGT"),("VECC","VILK"),
    ("VAAH","VAPO"),("VAAH","VABO"),("VAAH","VILK"),
    ("VAPO","VAID"),("VAPO","VAAU"),("VAPO","VOGO"),
    ("VOCI","VOTV"),("VOCI","VOCL"),("VOCI","VOTR"),
    ("VOGO","VOML"),("VOGO","VOTV"),("VOGO","VEBS"),
    ("VIJP","VILK"),("VIJP","VEPT"),("VIJP","VIDP"),
    ("VILK","VEPT"),("VEPT","VEGT"),("VEGT","VISR"),
    ("VIAR","VIDP"),("VISR","VIDP"),("VOBZ","VOMM"),
    ("VOBZ","VOBL"),("VABM","VOBL"),("VAAU","VABB"),
    ("VOPC","VOMM"),("VIST","VIDP"),("VISM","VIDP"),("VIBY","VIDP"),
    ("VIDP","VEGY"),("VEGY","VIDP"),("VIDP","VEDH"),("VEDH","VIDP"),
    ("VECC","VEPU"),("VEPU","VECC"),("VIDP","VARP"),("VARP","VIDP"),
    ("VABI","VABB"),("VABB","VABI"),("VEAP","VERC"),("VERC","VEAP"),
    ("VERC","VIDP"),("VIDP","VERC"),("VEDO","VECC"),("VECC","VEDO"),
    ("VEBN","VIDP"),("VIDP","VEBN"),("VIAL","VABB"),("VABB","VIAL"),
    ("VEJH","VOBL"),("VOBL","VEJH"),("VEBD","VECC"),("VECC","VEBD"),
    ("VEIM","VEGT"),("VEGT","VEIM"),("VEAT","VECC"),("VECC","VEAT"),
    ("VOPB","VOMM"),("VOMM","VOPB"),
]
# Complete one reverse link for each domestic airport that otherwise had
# no inbound or outbound service. Append after the existing pairs so existing
# route identifiers stay stable.
for _airport in AIRPORT_ROWS:
    _icao = _airport[0]
    if not any(origin == _icao for origin, _ in ROUTE_PAIRS):
        _incoming = next((origin for origin, dest in ROUTE_PAIRS if dest == _icao), None)
        if _incoming is not None: ROUTE_PAIRS.append((_icao, _incoming))
    if not any(dest == _icao for _, dest in ROUTE_PAIRS):
        _outgoing = next((dest for origin, dest in ROUTE_PAIRS if origin == _icao), None)
        if _outgoing is not None: ROUTE_PAIRS.append((_outgoing, _icao))

# International connections always have one Indian endpoint. Append to keep
# existing domestic route identifiers stable.
for _i, (_code, *_rest) in enumerate(INTERNATIONAL_AIRPORT_ROWS[:ORIGINAL_INTERNATIONAL_COUNT]):
    _hub = "VABB" if _i % 2 == 0 else "VIDP"
    ROUTE_PAIRS.extend([(_hub, _code), (_code, _hub)])
for _code, _links in REGIONAL_LINKS.items():
    for _other in _links:
        if (_other, _code) not in ROUTE_PAIRS:
            ROUTE_PAIRS.extend([(_other, _code), (_code, _other)])
for _code, *_rest in INTERNATIONAL_AIRPORT_ROWS:
    for _hub in INTERNATIONAL_LINKS.get(_code, []):
        if (_hub, _code) not in ROUTE_PAIRS:
            ROUTE_PAIRS.extend([(_hub, _code), (_code, _hub)])

def _haversine(a, b):
    import math
    r=6371.0088
    p1,p2=math.radians(a.lat),math.radians(b.lat)
    dp=math.radians(b.lat-a.lat); dl=math.radians(b.lon-a.lon)
    x=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*r*math.asin(math.sqrt(x))

ROUTES: List[Route] = []
for i,(o,d) in enumerate(ROUTE_PAIRS,1):
    dist=_haversine(AIRPORTS[o],AIRPORTS[d])
    freq=2 if dist > 700 else 1
    ROUTES.append(Route(f"R{i:03d}",o,d,round(dist,1),freq,freq))

# These routes are for newly spawned traffic, leaving the checkpoint's existing
# deterministic route count and IDs untouched. Every connection includes India.
EXPANSION_ROUTES: List[Route] = []
for _code, *_ in INTERNATIONAL_EXPANSION_ROWS:
    for _hub in ("VIDP", "VABB"):
        for _origin, _destination in ((_hub, _code), (_code, _hub)):
            EXPANSION_ROUTES.append(Route(
                f"X{len(EXPANSION_ROUTES)+1:03d}", _origin, _destination,
                round(_haversine(AIRPORTS[_origin], AIRPORTS[_destination]), 1), 1, 1))
TRAFFIC_ROUTES = ROUTES + EXPANSION_ROUTES

DEFAULT_CONFIG = V6Config()
