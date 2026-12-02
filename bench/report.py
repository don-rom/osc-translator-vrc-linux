# -*- coding: utf-8 -*-
"""Зведення результатів: якість (WER/CER) vs швидкість у режимі realtime."""
import glob, json, os, statistics as st, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import wer, cer, norm
from simulate import simulate

TRANSLATE_LATENCY = float(os.environ.get("TR_LAT", "0.76"))  # заміряно для googletrans
RES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")

ORDER = ["parakeet-q4_0", "parakeet-q4_k", "parakeet-q8_0", "parakeet-f16", "parakeet-f32",
         "gpu-small", "gpu-medium", "gpu-large-v3-turbo", "gpu-large-v3",
         "moonshine-base", "cpu-small", "cpu-medium"]

SIZE_MB = {}


def agg(path):
    d = json.load(open(path, encoding="utf-8"))
    rows = []
    for u in d["utterances"]:
        sim = simulate(u["passes"], u["dur"], TRANSLATE_LATENCY)
        w_fin, nw = wer(u["ref"], sim["final_text"])
        c_fin, _ = cer(u["ref"], sim["final_text"])
        w_disp, _ = wer(u["ref"], sim["displayed"])
        c_disp, _ = cer(u["ref"], sim["displayed"])
        rows.append(dict(dur=u["dur"], words=nw,
                         w_fin=w_fin, c_fin=c_fin, w_disp=w_disp, c_disp=c_disp,
                         **{k: sim[k] for k in ("rtf_final", "compute_final", "compute_total",
                                                "tail_latency", "update_latency",
                                                "tail_wait", "tail_display", "tail_silence",
                                                "updates_planned", "updates_dropped",
                                                "max_queue_wait")}))
    # WER рахуємо як зважений по словах (стандартна практика), а не як середнє по репліках
    tot_w = sum(r["words"] for r in rows)
    def wavg(key):
        return sum(r[key] * r["words"] for r in rows) / tot_w
    upl = [r["update_latency"] for r in rows if r["update_latency"] is not None]
    return {
        "label": d["label"], "device": d["device"], "model": d["model"],
        "n": len(rows), "words": tot_w,
        "wer_final": wavg("w_fin"), "cer_final": wavg("c_fin"),
        "wer_shown": wavg("w_disp"), "cer_shown": wavg("c_disp"),
        "rtf": st.median([r["rtf_final"] for r in rows]),
        "final_s": st.median([r["compute_final"] for r in rows]),
        "compute_per_utt": st.mean([r["compute_total"] for r in rows]),
        "tail": st.median([r["tail_latency"] for r in rows]),
        "tail_wait": st.median([r["tail_wait"] for r in rows]),
        "tail_compute": st.median([r["compute_final"] for r in rows]),
        "tail_display": st.median([r["tail_display"] for r in rows]),
        "tail_silence": 0.5,
        "tail_p90": sorted(r["tail_latency"] for r in rows)[int(0.9 * len(rows))],
        "update_lat": st.median(upl) if upl else float("nan"),
        "drop_rate": sum(r["updates_dropped"] for r in rows) / max(1, sum(r["updates_planned"] for r in rows)),
        "queue_wait": max(r["max_queue_wait"] for r in rows),
    }


def main():
    res = []
    for lbl in ORDER:
        p = os.path.join(RES, f"{lbl}.json")
        if os.path.exists(p):
            res.append(agg(p))
    if not res:
        print("немає результатів"); return

    print(f"\nВибірка: FLEURS uk_ua test, {res[0]['n']} реплік, {res[0]['words']} слів еталона")
    print(f"Затримка перекладу googletrans у симуляції: {TRANSLATE_LATENCY:.2f}с на шматок\n")

    hdr = (f"{'режим':<20}{'WER фін':>9}{'WER пок':>9}{'CER фін':>9}"
           f"{'RTF':>7}{'фінал,с':>9}{'хвіст,с':>9}{'p90,с':>8}{'онов,с':>8}{'втрач':>7}")
    print(hdr); print("─" * len(hdr))
    for r in res:
        print(f"{r['label']:<20}{r['wer_final']*100:>8.1f}%{r['wer_shown']*100:>8.1f}%"
              f"{r['cer_final']*100:>8.1f}%{r['rtf']:>7.3f}{r['final_s']:>9.2f}"
              f"{r['tail']:>9.1f}{r['tail_p90']:>8.1f}{r['update_lat']:>8.1f}"
              f"{r['drop_rate']*100:>6.0f}%")
    print()
    print("WER фін — по фінальному проходу (вся фраза цілком)")
    print("WER пок — по тексту, який РЕАЛЬНО побачив співрозмовник у чатбоксі")
    print("хвіст   — с від кінця фрази до появи останнього шматка перекладу (медіана)")
    print("онов    — с від межі вікна до появи проміжного оновлення (медіана)")
    print("втрач   — частка проміжних оновлень, скинутих через переповнення черги")

    name = "summary.json" if os.environ.get("HOLD_LAST_WORD", "1") != "0" else "summary_old.json"
    with open(os.path.join(RES, name), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
