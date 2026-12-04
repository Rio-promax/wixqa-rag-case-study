"""B2 盲核：用 runs/41_offline_penalty_diag/evidence_checklist.md 固定后的清单，
对 2 条历史答案 + 12 条新答案逐条打同一套错漏标记，统计同输入波动与跨输入差异。
不调用模型。输出 repeat_audit.md / repeat_audit.json。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "runs" / "41_offline_penalty_diag"

def norm(a: str) -> str:
    """去掉 Markdown 强调符，避免 `press **Enter**` 之类的假阴性。"""
    return a.replace("*", "").replace("`", "")


RULES = {
    "expertwritten-0056": {
        "O1_omits_trash": lambda a: "trash" not in a.lower(),
        "O2_omits_upgrade_premium": lambda a: "upgrade" not in a.lower() and "premium" not in a.lower(),
        "O3_contradicts_free_limit": lambda a: bool(re.search(r"unlimited free|unlimited (?:number of )?(?:free )?websites|free sites without (?:any )?limit", a, re.I)),
        "O4_omits_free_site_limit": lambda a: not bool(re.search(r"limit (?:of|for) free sites|free-site limit|free sites you can have", a, re.I)),
        "O5_misreads_50_workspaces": lambda a: bool(re.search(r"(belong to|join) up to 50 workspaces|up to 50 workspaces", a, re.I)),
        "O6_omits_one_plan_per_site": lambda a: not bool(re.search(r"(one site only|covers one site|cannot cover multiple sites|own plan|each site needs its own)", a, re.I)),
    },
    "expertwritten-0181": {
        "P1_no_live_test_steps": lambda a: not (
            bool(re.search(r"enter[^.]{0,110}(?:url|domain)", norm(a), re.I))
            and bool(re.search(r"(?:click|select|run)\s+(?:the\s+)?test live url", norm(a), re.I))
        ),
        "P2_omits_enter_key": lambda a: not bool(re.search(r"(press|click|hit) (?:the )?enter(?: key)?", norm(a), re.I)),
        "P3_omits_www": lambda a: "www" not in a.lower(),
        "P4_no_warning_error_distinction": lambda a: not (
            bool(re.search(r"warning[^.]{0,160}(necessaril|may not|don.t always|might require attention|do not always)", norm(a), re.I))
            and bool(re.search(r"error[^.]{0,160}(prevent|does not index|need to (?:take )?action|fix|correct)", norm(a), re.I))
        ),
        "P5_omits_error_link": lambda a: "using-google-search-console-to-resolve-seo-issues" not in a.lower() and "learn more about specific errors" not in a.lower(),
        "P6_omits_eligibility_caveat": lambda a: not bool(re.search(r"does not guarantee|doesn.t guarantee|not guarantee|doesn.t confirm", norm(a), re.I)),
    },
}


def load(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.open(encoding="utf-8") if x.strip()]


def main() -> None:
    hist = {
        "R38-B": {r["qid"]: r for r in load(ROOT / "runs/38_p60v2_ab/armB_v4_7_struct_final.jsonl")},
        "R39": {r["qid"]: r for r in load(ROOT / "runs/39_v4_8_anchor_struct_p60v2/v4_8_anchor_struct.jsonl")},
    }
    samples: dict[str, dict[str, list[dict]]] = {q: {"R38-B": [], "R39": []} for q in RULES}
    for q in RULES:
        for arm in ("R38-B", "R39"):
            r = dict(hist[arm][q])
            r["source"] = f"{arm}_historical"
            samples[q][arm].append(r)
    for f in sorted(OUT.glob("repeat_*.jsonl")):
        qid = "expertwritten-" + f.name.split("_")[1]
        arm = "R38-B" if f.name.split("_")[2] == "B" else "R39"
        r = load(f)[0]
        r["source"] = f.name
        samples[qid][arm].append(r)

    report: dict[str, dict] = {}
    L = ["# B2 盲核结果：同一份清单核对历史 + 新答案", ""]
    L.append("- 清单固定在 `evidence_checklist.md`（先于 12 次新作答写入）。")
    L.append("- 每个「臂」= 一套完整输入；R38-B 臂 4 条（1 历史 + 3 新），R39 臂 4 条。")
    L.append("- 标记为真 = 该答案出现此错漏；只用于坏例诊断，不作 F / 随机性证明。")
    L.append("")
    for q, arms in samples.items():
        L.append(f"## {q}")
        L.append("")
        L.append("| 来源 | " + " | ".join(RULES[q]) + " |")
        L.append("|---|---|" + "---|" * len(RULES[q]))
        report[q] = {}
        for arm, recs in arms.items():
            report[q][arm] = {}
            for r in recs:
                a = r.get("answer") or ""
                flags = {k: bool(fn(norm(a) if q == "expertwritten-0181" else a)) for k, fn in RULES[q].items()}
                report[q][arm][r["source"]] = {"flags": flags, "chars": len(a), "answer": a}
                L.append(f"| {r['source']} | " + " | ".join("✓" if flags[k] else "—" for k in RULES[q]) + " |")
            L.append("")
            cnt = {k: sum(v["flags"][k] for v in report[q][arm].values()) for k in RULES[q]}
            report[q][arm]["_counts"] = cnt
            L.append(f"- {arm} 4 条错漏计数: {cnt}")
            L.append(f"- {arm} 内部是否全同: " + str(len({tuple(v['flags'].values()) for k, v in report[q][arm].items() if k != '_counts'}) == 1))
            L.append("")
        L.append("### 同输入波动 / 跨输入差异")
        for arm in arms:
            profiles = {tuple(v["flags"].values()) for k, v in report[q][arm].items() if k != "_counts"}
            L.append(f"- {arm} 臂内不同错漏画像数: {len(profiles)}")
        a0 = {k: report[q]["R38-B"][k]["flags"] for k in report[q]["R38-B"] if k != "_counts"}
        a1 = {k: report[q]["R39"][k]["flags"] for k in report[q]["R39"] if k != "_counts"}
        L.append("- 两臂历史答案画像是否相同: " + str(a0[f"R38-B_historical"] == a1[f"R39_historical"]))
        L.append("- 两臂各 4 条画像集合是否相同: " + str(
            {tuple(x.values()) for x in a0.values()} == {tuple(x.values()) for x in a1.values()}))
        L.append("")
    (OUT / "repeat_audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "repeat_audit.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT / "repeat_audit.md")


if __name__ == "__main__":
    main()
