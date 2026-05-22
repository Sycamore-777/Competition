import re

from ext_llm import extract_with_llm, extract_with_llm_with_meta, set_llm_config, get_llm_config


def _normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    return text


_CDM_ID_RE = re.compile(r"(CDM-\d{8}-\d{3,})", re.IGNORECASE)
_CONJ_ID_RE = re.compile(r"(CONJ-\d{8}-\d{3,})", re.IGNORECASE)
_NORAD_5D_RE = re.compile(r"\b(\d{5})\b")
_ISO8601_RE = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)")
_CHINESE_TCA_RE = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日\s*(\d{1,2})\s*时\s*(\d{1,2})\s*分\s*(\d{1,2})\s*秒")
_FLOAT_RE = re.compile(r"([\d,]+\.\d+|\d+\.\d+)")
_INT_RE = re.compile(r"\b(\d+)\b")
_RTN_RE = re.compile(r"(?<![A-Za-z\u4e00-\u9fff])(RTN|RIN|RIC)(?![A-Za-z\u4e00-\u9fff])", re.IGNORECASE)
_NORAD_OBJ_NAME_RE = re.compile(r"NORAD\s*编号\s*(?:为|是)?\s*(\d{5})\s*(?:的|,)?\s*(?:空间碎片|卫星|物体|目标|object|debris|satellite)?\s*[\"\u201c\u2018\u300c\u300e《]?([\w\u4e00-\u9fff-]{2,30})[\"\u201d\u2019\u300d\u300f》]?", re.IGNORECASE)

_CDM_FIELDS = [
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


def _find_closest(line_list: list[str], keywords: list[str], value_re, value_group: int = 0, value_mapper=None):
    for i, line in enumerate(line_list):
        hits = sum(1 for kw in keywords if kw.lower() in line.lower())
        if hits < 1:
            continue
        m = value_re.search(line)
        if m:
            val = m.group(value_group) if value_group else m.group()
            return value_mapper(val) if value_mapper else val
        if i + 1 < len(line_list):
            m = value_re.search(line_list[i + 1])
            if m:
                val = m.group(value_group) if value_group else m.group()
                return value_mapper(val) if value_mapper else val
    return None


def _find_anywhere(text: str, value_re, value_group: int = 0, value_mapper=None):
    m = value_re.search(text)
    if m:
        val = m.group(value_group) if value_group else m.group()
        return value_mapper(val) if value_mapper else val
    return None


def _find_value_in_range(line_list: list[str], start_kw: str, end_kw: str | None, value_re, value_mapper=None):
    for i, line in enumerate(line_list):
        if start_kw.lower() in line.lower():
            search_range = line_list[i: i + 5] if end_kw else line_list[i: i + 3]
            for rline in search_range:
                m = value_re.search(rline)
                if m:
                    val = m.group()
                    return value_mapper(val) if value_mapper else val
            break
    return None


def _list_lines(text: str) -> list[str]:
    return [l.strip() for l in text.split("\n") if l.strip()]


def _find_float_near(text: str, keywords: list[str]):
    float_positions = [(m.start(), float(m.group(1).replace(",", ""))) for m in _FLOAT_RE.finditer(text)]
    if not float_positions:
        return None
    best_val = None
    best_dist = float("inf")
    for kw in keywords:
        pos = text.lower().find(kw.lower())
        if pos < 0:
            continue
        for fs, fv in float_positions:
            d = abs(fs - pos)
            if d < best_dist:
                best_dist = d
                best_val = fv
    return best_val


def _extract_norad_pair(lines: list[str]):
    norad_ids = _NORAD_5D_RE.findall(" ".join(lines))
    if len(norad_ids) >= 2:
        return norad_ids[0], norad_ids[1]
    return None, None


def _extract_names_pair(lines: list[str], norad_id1: str | None, norad_id2: str | None):
    primary_name = None
    secondary_name = None

    for line in lines:
        lower = line.lower()
        if "主星" in line or "primary" in lower:
            for j in range(len(lines)):
                pass
            m = re.search(r"(?:主星名称|主星|Primary\s*Object|primary_object_name)[：:\s]+(\S+)", line, re.IGNORECASE)
            if m:
                primary_name = m.group(1)
            else:
                for j in range(len(lines)):
                    candidate = lines[j].strip()
                    if candidate and not _NORAD_5D_RE.search(candidate) and not any(kw in candidate for kw in ["norad", "编号", "主星", "副星"]):
                        primary_name = candidate
                        break
        if "副星" in line or "secondary" in lower:
            m = re.search(r"(?:副星名称|副星|Secondary\s*Object|secondary_object_name)[：:\s]+(\S+)", line, re.IGNORECASE)
            if m:
                secondary_name = m.group(1)
            else:
                for j in range(len(lines)):
                    candidate = lines[j].strip()
                    if candidate and not _NORAD_5D_RE.search(candidate) and not any(kw in candidate for kw in ["norad", "编号", "副星", "主星"]):
                        secondary_name = candidate
                        break

    if not primary_name or not secondary_name:
        norad_name_map = {}
        for m in _NORAD_OBJ_NAME_RE.finditer(" ".join(lines)):
            nid = m.group(1)
            name = m.group(2).strip() if m.group(2) else None
            if name and len(name) > 1:
                norad_name_map[nid] = name
        if norad_id1 and norad_id1 in norad_name_map and not primary_name:
            primary_name = norad_name_map[norad_id1]
        if norad_id2 and norad_id2 in norad_name_map and not secondary_name:
            secondary_name = norad_name_map[norad_id2]

    if not primary_name:
        for m in re.finditer(r'[\"「『]([\w-]{4,})[\"」』]', " ".join(lines)):
            name = m.group(1)
            if not _NORAD_5D_RE.fullmatch(name):
                primary_name = name
                break

    if not secondary_name:
        seen = {primary_name} if primary_name else set()
        for m in re.finditer(r'[\"「『]([\w-]{4,})[\"」』]', " ".join(lines)):
            name = m.group(1)
            if name not in seen and not _NORAD_5D_RE.fullmatch(name):
                secondary_name = name
                seen.add(name)
                break

    return primary_name, secondary_name


def _extract_cdm_fields_regex(text: str) -> dict:
    text = _normalize(text)
    lines = _list_lines(text)
    flat = " ".join(lines)

    errors: list[str] = []

    message_id = _find_closest(lines, ["消息编号", "message_id", "message id", "cdm-"], _CDM_ID_RE)
    if not message_id:
        message_id = _find_anywhere(flat, _CDM_ID_RE)
    if not message_id:
        errors.append("message_id")

    conjunction_id = _find_closest(lines, ["交会事件", "conjunction_id", "conjunction id", "conj-"], _CONJ_ID_RE)
    if not conjunction_id:
        conjunction_id = _find_anywhere(flat, _CONJ_ID_RE)
    if not conjunction_id:
        errors.append("conjunction_id")

    norad1, norad2 = _extract_norad_pair(lines)
    if not norad1:
        errors.append("primary_norad_id")
    if not norad2:
        errors.append("secondary_norad_id")

    primary_name, secondary_name = _extract_names_pair(lines, norad1, norad2)
    if not primary_name:
        errors.append("primary_object_name")
    if not secondary_name:
        errors.append("secondary_object_name")

    tca_utc = _find_closest(lines, ["tca", "时间", "time", "utc"], _ISO8601_RE)
    if not tca_utc:
        tca_utc = _find_anywhere(flat, _ISO8601_RE)
    if not tca_utc:
        m = _CHINESE_TCA_RE.search(flat)
        if m:
            y, mo, d, h, mi, s = m.groups()
            tca_utc = f"{y}-{int(mo):02d}-{int(d):02d}T{int(h):02d}:{int(mi):02d}:{int(s):02d}Z"
    if not tca_utc:
        errors.append("tca_utc")

    numbers = _FLOAT_RE.findall(flat)
    miss_distance = _find_float_near(flat, ["距离", "miss", "distance", "最近距离"])
    rel_speed = _find_float_near(flat, ["速度", "speed", "relative", "velocity", "相对速度"])
    coll_prob = _find_float_near(flat, ["概率", "probability", "collision", "碰撞概率"])

    if miss_distance is None:
        errors.append("miss_distance_m")
    if rel_speed is None:
        errors.append("relative_speed_mps")
    if coll_prob is None:
        errors.append("collision_probability")

    reference_frame = _find_closest(lines, ["参考系", "参考", "reference", "frame", "坐标"], _RTN_RE)
    if not reference_frame:
        reference_frame = _find_anywhere(flat, _RTN_RE)
    if not reference_frame:
        errors.append("reference_frame")

    covariance_present = None
    for line in lines:
        lower = line.lower()
        if any(kw in lower for kw in ["协方差", "covariance"]):
            m = re.search(r"\b(True|False|true|false|是|否)\b", line)
            if m:
                val = m.group(1)
                covariance_present = val.lower() in ("true", "是")
            else:
                covariance_present = True
            break
    if covariance_present is None:
        errors.append("covariance_present")

    if errors:
        preview = flat[:800]
        raise ValueError(
            f"Failed to extract fields: {', '.join(errors)}. "
            f"Parsed text preview:\n{preview}"
        )

    return {
        "message_id": message_id,
        "conjunction_id": conjunction_id,
        "primary_object_name": primary_name,
        "secondary_object_name": secondary_name,
        "primary_norad_id": norad1,
        "secondary_norad_id": norad2,
        "tca_utc": tca_utc,
        "miss_distance_m": miss_distance,
        "relative_speed_mps": rel_speed,
        "collision_probability": coll_prob,
        "reference_frame": reference_frame,
        "covariance_present": covariance_present,
    }


def extract_cdm_fields(text: str) -> dict:
    """LLM 优先抽取 CDM 字段，失败时回退到正则引擎。"""

    llm_result = extract_with_llm(text)
    if llm_result is not None:
        import logging
        _log = logging.getLogger("cdm.extractor")
        _log.info("LLM 抽取成功")
        return llm_result

    return _extract_cdm_fields_regex(text)


def extract_cdm_fields_with_meta(text: str) -> dict:
    """抽取 CDM 字段，并在 LLM 成功时附带精确 token usage。"""
    llm_result = extract_with_llm_with_meta(text)
    if llm_result is not None:
        import logging
        _log = logging.getLogger("cdm.extractor")
        _log.info("LLM 抽取成功 usage=%s", llm_result.get("llm_usage"))
        return llm_result

    return {
        "cdm_clean": _extract_cdm_fields_regex(text),
        "llm_usage": None,
        "extractor_source": "regex",
    }
