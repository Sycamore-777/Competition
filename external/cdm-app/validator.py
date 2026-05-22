import re

REQUIRED_FIELDS = [
    "message_id",
    "conjunction_id",
    "primary_object_name",
    "secondary_object_name",
    "primary_norad_id",
    "secondary_norad_id",
    "tca_utc",
    "miss_distance_m",
    "relative_speed_mps",
    "collision_probability",
    "reference_frame",
    "covariance_present",
]

CODE_PATTERN = re.compile(r"^(CDM|CONJ)-(\d{8})-(\d{3})$")
ISO8601_STRICT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
NORAD_PATTERN = re.compile(r"^\d{5}$")


def _extract_cdm(data: dict) -> dict:
    if "cdm_clean" in data:
        return data["cdm_clean"]
    return data


def validate_cdm(data: dict) -> tuple[bool, list[dict]]:
    errors: list[dict] = []
    cdm = _extract_cdm(data)

    for field in REQUIRED_FIELDS:
        if field not in cdm or cdm[field] is None or cdm[field] == "":
            errors.append({
                "error_code": 3001,
                "field": field,
                "msg": f"Field '{field}' is missing or empty",
            })

    if "message_id" in cdm and cdm["message_id"]:
        mid = str(cdm["message_id"])
        m = CODE_PATTERN.match(mid)
        if not m:
            errors.append({
                "error_code": 3002,
                "field": "message_id",
                "msg": f"Invalid format '{mid}', expected CDM-YYYYMMDD-NNN",
            })

    if "conjunction_id" in cdm and cdm["conjunction_id"]:
        cid = str(cdm["conjunction_id"])
        m = CODE_PATTERN.match(cid)
        if not m:
            errors.append({
                "error_code": 3002,
                "field": "conjunction_id",
                "msg": f"Invalid format '{cid}', expected CONJ-YYYYMMDD-NNN",
            })
        elif not cid.startswith("CONJ-"):
            errors.append({
                "error_code": 3002,
                "field": "conjunction_id",
                "msg": f"conjunction_id must start with CONJ-, got '{cid}'",
            })

    if "message_id" in cdm and cdm["message_id"]:
        mid = str(cdm["message_id"])
        m = CODE_PATTERN.match(mid)
        if m and not mid.startswith("CDM-"):
            errors.append({
                "error_code": 3002,
                "field": "message_id",
                "msg": f"message_id must start with CDM-, got '{mid}'",
            })

    if "tca_utc" in cdm and cdm["tca_utc"]:
        tca = str(cdm["tca_utc"])
        if not ISO8601_STRICT.match(tca):
            errors.append({
                "error_code": 3002,
                "field": "tca_utc",
                "msg": f"Invalid ISO8601 format '{tca}', expected YYYY-MM-DDTHH:MM:SSZ",
            })

    if "primary_norad_id" in cdm and cdm["primary_norad_id"]:
        nid = str(cdm["primary_norad_id"])
        if not NORAD_PATTERN.match(nid):
            errors.append({
                "error_code": 3002,
                "field": "primary_norad_id",
                "msg": f"Invalid NORAD ID '{nid}', expected 5-digit numeric string",
            })

    if "secondary_norad_id" in cdm and cdm["secondary_norad_id"]:
        nid = str(cdm["secondary_norad_id"])
        if not NORAD_PATTERN.match(nid):
            errors.append({
                "error_code": 3002,
                "field": "secondary_norad_id",
                "msg": f"Invalid NORAD ID '{nid}', expected 5-digit numeric string",
            })

    if "miss_distance_m" in cdm and cdm["miss_distance_m"] is not None:
        try:
            val = float(cdm["miss_distance_m"])
            if val <= 0:
                errors.append({
                    "error_code": 3003,
                    "field": "miss_distance_m",
                    "msg": f"miss_distance_m must be > 0, got {val}",
                })
        except (TypeError, ValueError):
            errors.append({
                "error_code": 3003,
                "field": "miss_distance_m",
                "msg": f"miss_distance_m must be numeric, got '{cdm['miss_distance_m']}'",
            })

    if "relative_speed_mps" in cdm and cdm["relative_speed_mps"] is not None:
        try:
            val = float(cdm["relative_speed_mps"])
            if val <= 0:
                errors.append({
                    "error_code": 3003,
                    "field": "relative_speed_mps",
                    "msg": f"relative_speed_mps must be > 0, got {val}",
                })
        except (TypeError, ValueError):
            errors.append({
                "error_code": 3003,
                "field": "relative_speed_mps",
                "msg": f"relative_speed_mps must be numeric, got '{cdm['relative_speed_mps']}'",
            })

    if "collision_probability" in cdm and cdm["collision_probability"] is not None:
        try:
            val = float(cdm["collision_probability"])
            if val < 0 or val > 1:
                errors.append({
                    "error_code": 3003,
                    "field": "collision_probability",
                    "msg": f"collision_probability must be 0 <= p <= 1, got {val}",
                })
        except (TypeError, ValueError):
            errors.append({
                "error_code": 3003,
                "field": "collision_probability",
                "msg": f"collision_probability must be numeric, got '{cdm['collision_probability']}'",
            })

    if "reference_frame" in cdm and cdm["reference_frame"]:
        rf = str(cdm["reference_frame"]).upper()
        if rf != "RTN":
            errors.append({
                "error_code": 3003,
                "field": "reference_frame",
                "msg": f"reference_frame only supports RTN, got '{cdm['reference_frame']}'",
            })

    if "covariance_present" in cdm and cdm["covariance_present"] is not None:
        cp = cdm["covariance_present"]
        if not isinstance(cp, bool):
            errors.append({
                "error_code": 3002,
                "field": "covariance_present",
                "msg": f"covariance_present must be boolean, got {type(cp).__name__}",
            })

    if "message_id" in cdm and cdm["message_id"] and "tca_utc" in cdm and cdm["tca_utc"]:
        mid = str(cdm["message_id"])
        m = CODE_PATTERN.match(mid)
        tca = str(cdm["tca_utc"])
        tm = ISO8601_STRICT.match(tca)
        if m and tm:
            msg_date = m.group(2)
            tca_date = tca[:10].replace("-", "")
            if msg_date != tca_date:
                errors.append({
                    "error_code": 3002,
                    "field": "message_id/tca_utc",
                    "msg": (
                        f"message_id date ({msg_date}) does not match "
                        f"tca_utc date ({tca_date})"
                    ),
                })

    valid = len(errors) == 0
    return valid, errors
