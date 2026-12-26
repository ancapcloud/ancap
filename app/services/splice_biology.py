"""Reference analysis for the classroom splicing puzzle «Загадка укороченного белка»."""

import json
import re

TASK_ID = "splice-shortened-protein"
TITLE = "Загадка укороченного белка"
CODING_DNA = "ATGGCTGTGAGTCCTTAGCAGTTATGA"

_AMINO = (
    "Phe Phe Leu Leu Ser Ser Ser Ser Tyr Tyr Stop Stop Cys Cys Stop Trp "
    "Leu Leu Leu Leu Pro Pro Pro Pro His His Gln Gln Arg Arg Arg Arg "
    "Ile Ile Ile Met Thr Thr Thr Thr Asn Asn Lys Lys Ser Ser Arg Arg "
    "Val Val Val Val Ala Ala Ala Ala Asp Asp Glu Glu Gly Gly Gly Gly"
).split()
CODONS = {
    a + b + c: _AMINO[16 * i + 4 * j + k]
    for i, a in enumerate("UCAG")
    for j, b in enumerate("UCAG")
    for k, c in enumerate("UCAG")
}
_ONE = dict(
    zip(
        "Ala Arg Asn Asp Cys Gln Glu Gly His Ile Leu Lys Met Phe Pro Ser Thr Trp Tyr Val".split(),
        "ARNDCQEGHILKMFPSTWYV",
        strict=True,
    )
)

PROMPT = (
    "Classroom biology task «Загадка укороченного белка». Coding DNA 5'→3': "
    "ATG-GCT-GTG-AGT-CCT-TAG-CAG-TTA-TGA. There is one eukaryotic intron; "
    "in RNA it starts with GU and ends with AG. "
    "1) Transcribe the coding strand. 2) Find every possible intron on the unmutated "
    "pre-mRNA (1-based, inclusive) that preserves the reading frame and yields a "
    "complete protein. 3) For each, give the mature mRNA and translate it from AUG "
    "to the first stop codon. 4) Evaluate two separate mutations: "
    "4th triplet AGT→AAT, and 3rd triplet GTG→ATG. Say which one breaks the GU donor "
    "site of the intron. Return only compact JSON with keys: "
    "pre_mrna (RNA), splicing (array of objects, each with intron [start,end], "
    "mature_mrna (RNA), protein (three-letter amino acids joined by -)), "
    "mutation_4_breaks_donor (true/false), mutation_3_breaks_donor (true/false), "
    "breaks_donor (triplet number 3 or 4)."
)


def transcribe(dna: str) -> str:
    return dna.upper().replace("T", "U")


def translate(rna: str) -> dict:
    start = rna.find("AUG")
    if start < 0:
        return {"protein": "", "stop": None}
    protein = []
    for i in range(start, len(rna) - 2, 3):
        codon = rna[i : i + 3]
        amino = CODONS[codon]
        if amino == "Stop":
            return {"protein": "-".join(protein), "stop": codon}
        protein.append(amino)
    return {"protein": "-".join(protein), "stop": None}


def candidates(rna: str) -> list[dict]:
    rows = []
    for start in range(3, len(rna) - 1):
        if rna[start : start + 2] != "GU":
            continue
        for end in range(start + 3, len(rna) - 1):
            if rna[end - 1 : end + 1] != "AG":
                continue
            mature = rna[:start] + rna[end + 1 :]
            translated = translate(mature)
            rows.append(
                {
                    "intron": [start + 1, end + 1],
                    "intron_rna": rna[start : end + 1],
                    "mature_mrna": mature,
                    **translated,
                    "complete_orf": (
                        (end + 1 - start) % 3 == 0
                        and mature.startswith("AUG")
                        and translated["stop"] is not None
                    ),
                }
            )
    return rows


def reference() -> dict:
    pre = transcribe(CODING_DNA)
    all_candidates = candidates(pre)
    complete = [row for row in all_candidates if row["complete_orf"]]
    # Top-level fields show the first complete candidate for convenience.
    # Every complete candidate is valid under the stated GU...AG rule.
    primary = complete[0]
    donor = primary["intron"][0] - 1
    mutations = {}
    for key, position, change in (
        ("4", 10, "AGT→AAT"),
        ("3", 6, "GTG→ATG"),
    ):
        dna = list(CODING_DNA)
        dna[position] = "A"
        mutated = transcribe("".join(dna))
        breaks = mutated[donor : donor + 2] != "GU"
        if breaks:
            retained = translate(mutated)
            effect = {
                "if_intron_retained": retained,
                "alternative_splicing": candidates(mutated),
            }
        else:
            start, end = primary["intron"]
            mature = mutated[: start - 1] + mutated[end:]
            patterns = []
            for candidate in complete:
                first, last = candidate["intron"]
                spliced = mutated[: first - 1] + mutated[last:]
                patterns.append(
                    {
                        "intron": candidate["intron"],
                        "mature_mrna": spliced,
                        **translate(spliced),
                    }
                )
            effect = {
                "mature_mrna": mature,
                **translate(mature),
                "splicing": patterns,
            }
        mutations[key] = {
            "change": change,
            "position": position + 1,
            "pre_mrna": mutated,
            "breaks_donor": breaks,
            **effect,
        }
    return {
        "task_id": TASK_ID,
        "title": TITLE,
        "coding_dna": CODING_DNA,
        "pre_mrna": pre,
        "intron": primary["intron"],
        "intron_rna": primary["intron_rna"],
        "mature_mrna": primary["mature_mrna"],
        "protein": primary["protein"],
        "stop": primary["stop"],
        "breaks_donor": 3,
        "mutations": mutations,
        "complete_candidates": complete,
        "all_candidates": all_candidates,
        "unspliced": translate(pre),
    }


def _rna(value):
    if not isinstance(value, str):
        return None
    value = value.upper().strip()
    value = re.sub(r"^[53]['′’]\s*[-–]?\s*", "", value)
    value = re.sub(r"\s*[-–]?\s*[53]['′’]\s*$", "", value)
    return re.sub(r"[\s\-–]", "", value)


def _protein(value):
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        value = "-".join(value)
    if not isinstance(value, str):
        return None
    text = value.strip()
    parts = [p for p in re.split(r"[\s\-–—,]+", text) if p]
    if parts and parts[-1].lower() in ("stop", "*", "uua_stop"):
        parts.pop()
    if len(parts) == 1 and (
        parts[0][:1].upper() + parts[0][1:].lower()
    ) not in _ONE:
        reverse = {v: k for k, v in _ONE.items()}
        letters = parts[0].rstrip("*")
        if all(c in reverse for c in letters):
            return "-".join(reverse[c] for c in letters)
    return "-".join(p[:1].upper() + p[1:].lower() for p in parts)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def compare(answer: str) -> dict:
    """Require every complete splicing pattern, each with its own mature mRNA."""
    text = answer.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.S | re.I)
    if fenced:
        text = fenced.group(1)
    try:
        data = json.loads(text, object_pairs_hook=_unique_object)
    except (ValueError, TypeError):
        data = None
    if not isinstance(data, dict):
        return {
            "matches": False,
            "parsed": False,
            "fields": {},
            "matched_introns": [],
            "errors": ["Expected one JSON object without duplicate keys."],
        }

    ref = reference()
    expected = {tuple(c["intron"]): c for c in ref["complete_candidates"]}
    top_keys = {
        "pre_mrna",
        "splicing",
        "mutation_4_breaks_donor",
        "mutation_3_breaks_donor",
        "breaks_donor",
    }
    pattern_keys = {"intron", "mature_mrna", "protein"}
    errors = []
    matched = []
    splicing = data.get("splicing")
    if set(data) != top_keys:
        errors.append("Answer fields must match the requested JSON fields.")
    if not isinstance(splicing, list):
        errors.append("splicing must list every complete splicing pattern.")
    else:
        for pattern in splicing:
            if not isinstance(pattern, dict) or set(pattern) != pattern_keys:
                errors.append("Each splicing pattern must contain intron, mature_mrna, and protein.")
                continue
            intron = pattern["intron"]
            if not (
                isinstance(intron, list)
                and len(intron) == 2
                and all(type(x) is int for x in intron)
                and tuple(intron) in expected
            ):
                errors.append("Unknown or incomplete intron.")
                continue
            key = tuple(intron)
            candidate = expected[key]
            if key in matched:
                errors.append(f"Duplicate intron {intron}.")
                continue
            if (
                _rna(pattern["mature_mrna"]) != candidate["mature_mrna"]
                or _protein(pattern["protein"]) != candidate["protein"]
            ):
                errors.append(
                    f"Mature mRNA or protein does not match intron {intron}."
                )
                continue
            matched.append(key)
        missing = [list(key) for key in expected if key not in matched]
        if missing:
            errors.append(f"Missing correct splicing patterns for introns {missing}.")

    fields = {
        "pre_mrna": _rna(data.get("pre_mrna")) == ref["pre_mrna"],
        "splicing": not errors and len(matched) == len(expected),
        "mutation_4_breaks_donor": data.get("mutation_4_breaks_donor") is False,
        "mutation_3_breaks_donor": data.get("mutation_3_breaks_donor") is True,
        "breaks_donor": type(data.get("breaks_donor")) is int
        and data.get("breaks_donor") == 3,
    }
    return {
        "matches": all(fields.values()),
        "parsed": True,
        "fields": fields,
        "matched_introns": [list(key) for key in sorted(matched)],
        "errors": errors,
    }
