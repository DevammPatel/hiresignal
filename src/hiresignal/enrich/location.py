"""Location normalisation: free-text location -> (country ISO2, metro, region, remote flag).

A deliberately small, auditable gazetteer covering the metros that dominate tech hiring. Unknowns
stay NULL (and are counted in the data-quality page) instead of being guessed.
"""

from __future__ import annotations

import re

US_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY",
    "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND",
    "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "DC",
}
US_STATE_NAMES = (
    "california|new york|washington|texas|massachusetts|colorado|illinois|georgia|virginia|florida|"
    "north carolina|oregon|utah|arizona|pennsylvania|new jersey|michigan|minnesota|ohio|maryland|tennessee"
)

# metro label, ISO2, regex
METROS: list[tuple[str, str, str]] = [
    ("San Francisco Bay Area", "US", r"san francisco|\bsf\b|bay area|palo alto|mountain view|menlo park|"
                                     r"sunnyvale|san jose|redwood city|san mateo|oakland|cupertino|"
                                     r"santa clara|foster city|berkeley|south san francisco|hawthorne"),
    ("New York City", "US", r"new york|\bnyc\b|brooklyn|manhattan|jersey city"),
    ("Seattle", "US", r"seattle|bellevue|redmond|kirkland"),
    ("Los Angeles", "US", r"los angeles|\bla\b|santa monica|culver city|irvine|long beach|pasadena|el segundo"),
    ("Boston", "US", r"boston|cambridge, ma|somerville"),
    ("Austin", "US", r"austin"),
    ("Washington DC", "US", r"washington,? d\.?c|arlington, va|reston|mclean|bethesda"),
    ("Chicago", "US", r"chicago"),
    ("Denver/Boulder", "US", r"denver|boulder"),
    ("Atlanta", "US", r"atlanta"),
    ("Miami", "US", r"miami"),
    ("Dallas", "US", r"dallas|fort worth|plano"),
    ("Houston", "US", r"houston|starbase|mcgregor|brownsville|bastrop"),
    ("San Diego", "US", r"san diego"),
    ("Toronto", "CA", r"toronto|waterloo"),
    ("Vancouver", "CA", r"vancouver"),
    ("Montreal", "CA", r"montr[eé]al"),
    ("London", "GB", r"london"),
    ("Dublin", "IE", r"dublin"),
    ("Paris", "FR", r"paris"),
    ("Berlin", "DE", r"berlin"),
    ("Munich", "DE", r"munich|m[üu]nchen"),
    ("Amsterdam", "NL", r"amsterdam"),
    ("Madrid", "ES", r"madrid"),
    ("Barcelona", "ES", r"barcelona"),
    ("Lisbon", "PT", r"lisbon|lisboa"),
    ("Stockholm", "SE", r"stockholm"),
    ("Copenhagen", "DK", r"copenhagen"),
    ("Zurich", "CH", r"z[üu]rich"),
    ("Warsaw", "PL", r"warsaw|warszawa"),
    ("Tel Aviv", "IL", r"tel aviv"),
    ("Bengaluru", "IN", r"bengaluru|bangalore"),
    ("Mumbai", "IN", r"mumbai"),
    ("Delhi NCR", "IN", r"delhi|gurgaon|gurugram|noida"),
    ("Hyderabad", "IN", r"hyderabad"),
    ("Pune", "IN", r"pune"),
    ("Chennai", "IN", r"chennai"),
    ("Singapore", "SG", r"singapore"),
    ("Sydney", "AU", r"sydney"),
    ("Melbourne", "AU", r"melbourne"),
    ("Tokyo", "JP", r"tokyo"),
    ("Seoul", "KR", r"seoul"),
    ("São Paulo", "BR", r"s[ãa]o paulo"),
    ("Mexico City", "MX", r"mexico city|ciudad de m[eé]xico|cdmx"),
    ("Hong Kong", "HK", r"hong kong"),
]
_METRO_RES = [(m, c, re.compile(p, re.I)) for m, c, p in METROS]

COUNTRIES: list[tuple[str, str]] = [
    ("US", r"united states|\busa\b|\bu\.s\.a?\.?|\bus\b|america\b|" + US_STATE_NAMES),
    ("GB", r"united kingdom|\buk\b|england|scotland|wales|great britain"),
    ("CA", r"canada|ontario|british columbia|quebec|alberta"),
    ("DE", r"germany|deutschland"), ("FR", r"france"), ("NL", r"netherlands|holland"), ("IE", r"ireland"),
    ("ES", r"spain|españa"), ("PT", r"portugal"), ("IT", r"italy|milan|rome"), ("SE", r"sweden"),
    ("DK", r"denmark"), ("NO", r"norway|oslo"), ("FI", r"finland|helsinki"), ("CH", r"switzerland"),
    ("AT", r"austria|vienna"), ("BE", r"belgium|brussels"), ("PL", r"poland|krak[oó]w"), ("CZ", r"czech|prague"),
    ("RO", r"romania|bucharest"), ("GR", r"greece|athens"), ("EE", r"estonia|tallinn"), ("LT", r"lithuania|vilnius"),
    ("IL", r"israel"), ("AE", r"united arab emirates|\buae\b|dubai|abu dhabi"), ("SA", r"saudi|riyadh"),
    ("IN", r"india"), ("SG", r"singapore"), ("JP", r"japan"), ("KR", r"korea"), ("CN", r"china|shanghai|beijing"),
    ("HK", r"hong kong"), ("TW", r"taiwan|taipei"), ("AU", r"australia"), ("NZ", r"new zealand|auckland"),
    ("ID", r"indonesia|jakarta"), ("PH", r"philippines|manila"), ("MY", r"malaysia|kuala lumpur"),
    ("VN", r"vietnam|ho chi minh"), ("TH", r"thailand|bangkok"),
    ("BR", r"brazil|brasil"), ("MX", r"mexico|méxico"), ("AR", r"argentina|buenos aires"), ("CO", r"colombia|bogot[aá]|medell[ií]n"),
    ("CL", r"chile|santiago"), ("PE", r"peru|lima"), ("NG", r"nigeria|lagos"), ("KE", r"kenya|nairobi"),
    ("ZA", r"south africa|cape town|johannesburg"), ("EG", r"egypt|cairo"), ("TR", r"turkey|türkiye|istanbul"),
]
_COUNTRY_RES = [(c, re.compile(p, re.I)) for c, p in COUNTRIES]
COUNTRY_NAME_TO_ISO = {
    "united states": "US", "united kingdom": "GB", "canada": "CA", "germany": "DE", "france": "FR",
    "india": "IN", "netherlands": "NL", "ireland": "IE", "spain": "ES", "australia": "AU", "singapore": "SG",
    "japan": "JP", "brazil": "BR", "mexico": "MX", "israel": "IL", "switzerland": "CH", "sweden": "SE",
    "poland": "PL", "portugal": "PT", "denmark": "DK", "south korea": "KR", "italy": "IT",
}

REGION = {
    "US": "North America", "CA": "North America", "MX": "Latin America", "BR": "Latin America",
    "AR": "Latin America", "CO": "Latin America", "CL": "Latin America", "PE": "Latin America",
    "IN": "Asia-Pacific", "SG": "Asia-Pacific", "JP": "Asia-Pacific", "KR": "Asia-Pacific",
    "CN": "Asia-Pacific", "HK": "Asia-Pacific", "TW": "Asia-Pacific", "AU": "Asia-Pacific",
    "NZ": "Asia-Pacific", "ID": "Asia-Pacific", "PH": "Asia-Pacific", "MY": "Asia-Pacific",
    "VN": "Asia-Pacific", "TH": "Asia-Pacific", "IL": "Middle East & Africa", "AE": "Middle East & Africa",
    "SA": "Middle East & Africa", "NG": "Middle East & Africa", "KE": "Middle East & Africa",
    "ZA": "Middle East & Africa", "EG": "Middle East & Africa", "TR": "Europe",
}
EUROPE = {"GB", "IE", "FR", "DE", "NL", "BE", "LU", "ES", "PT", "IT", "SE", "DK", "NO", "FI", "IS", "CH", "AT",
          "PL", "CZ", "SK", "HU", "RO", "BG", "GR", "HR", "SI", "RS", "EE", "LV", "LT", "UA", "CY", "MT"}
_REMOTE_RE = re.compile(r"\bremote\b|anywhere|work from home|\bwfh\b|distributed", re.I)


def normalize_location(location_raw: str | None, country_hint: str | None = None,
                       workplace_type: str | None = None) -> dict:
    loc = (location_raw or "").strip()
    metro = country = None
    for name, iso, rx in _METRO_RES:
        if rx.search(loc):
            metro, country = name, iso
            break
    if country is None:
        m = re.search(r",\s*([A-Z]{2})\b", loc)
        if m and m.group(1) in US_STATES:
            country = "US"
    if country is None:
        for iso, rx in _COUNTRY_RES:
            if rx.search(loc):
                country = iso
                break
    if country is None and country_hint:
        h = country_hint.strip()
        country = h.upper() if len(h) == 2 else COUNTRY_NAME_TO_ISO.get(h.lower())
    is_remote = (workplace_type == "remote") or bool(_REMOTE_RE.search(loc))
    wt = workplace_type or ("remote" if is_remote else None)
    region = REGION.get(country) or ("Europe" if country in EUROPE else ("Other" if country else None))
    return {"country_code": country, "metro": metro, "region": region, "is_remote": is_remote,
            "workplace_type": wt}
