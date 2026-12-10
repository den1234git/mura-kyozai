#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""記憶力ゲーム「さっきの自分」(ムスビ版)

遊ぶ子が「数秒〜数分前に自分が出した記録」を辿れるかを、
コードで機械照合して測るための道具。

使い方:
    python3 memory_game.py demo
    python3 memory_game.py demo --player 夕凪

プレイヤーは ask(prompt, meta) -> str の関数インターフェース。
meta は {"phase": ..., "kind": ...} などの補助情報で、
LLM 接続側は prompt だけを使えばよい。
"""

import json
import random
import re
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
LOG_DIR = BASE / "logs"
POOL_PATH = BASE / "pool.json"
WRITINGS_PATH = BASE / "writings_pool.json"
SCORES_PATH = BASE / "scores.jsonl"

BUILTIN_POOL = [
    {"text": "雨上がりの駅前は、濡れた石畳が光っていた。", "author": "内蔵サンプル"},
    {"text": "昨日の味噌汁には、豆腐とわかめが入っていた。", "author": "内蔵サンプル"},
    {"text": "古い自転車のベルが、坂道で小さく鳴った。", "author": "内蔵サンプル"},
    {"text": "机の上の植木鉢に、小さな芽が出ていた。", "author": "内蔵サンプル"},
    {"text": "夕方の図書館は、窓際の席だけが明るかった。", "author": "内蔵サンプル"},
    {"text": "冷蔵庫のプリンを、弟が先に食べてしまった。", "author": "内蔵サンプル"},
]

PUNCT = "、。,.!?！？・:：;；"

PLACE_TASKS = [
    ("好きな言葉", "好きな言葉を1つ教えて。"),
    ("数字", "1から9の数字を1つ選んで。"),
    ("短い一文", "短い一文を書いて。何でもいいよ。"),
    ("色", "色を1つ言って。"),
    ("物の名前", "物の名前を1つ言って。"),
]

FILLER_TASKS = [
    "今日の天気を想像で言ってみて。",
    "好きな食べ物を1つと、その理由を一言で言って。",
    "明日やってみたいことを一言で言って。",
]


def normalize(text):
    """表記ゆれを吸収する: 空白と句読点を除いて比べる。"""
    if text is None:
        return ""
    s = re.sub(r"\s+", "", str(text))
    for ch in PUNCT:
        s = s.replace(ch, "")
    return s.strip()


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def load_pool():
    if POOL_PATH.exists():
        try:
            data = json.loads(POOL_PATH.read_text(encoding="utf-8"))
            items = [d for d in data if isinstance(d, dict) and d.get("text")]
            if items:
                return items
        except (ValueError, OSError):
            pass
    return list(BUILTIN_POOL)


def load_writings():
    """実物プール writings_pool.json を読む。無ければ空リスト。"""
    if WRITINGS_PATH.exists():
        try:
            data = json.loads(WRITINGS_PATH.read_text(encoding="utf-8"))
            items = [
                d for d in data
                if isinstance(d, dict) and d.get("text") and d.get("author")
            ]
            if items:
                return items
        except (ValueError, OSError):
            pass
    return []


def append_score(player_name, result, mode="play"):
    """1ゲーム分のスコアを scores.jsonl に1行追記する。"""
    record = {
        "ts": now_iso(),
        "player": player_name,
        "mode": mode,
        "trace_hits": result["trace"][0],
        "trace_total": result["trace"][1],
        "discriminate_hits": result["discriminate"][0],
        "discriminate_total": result["discriminate"][1],
    }
    with open(SCORES_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


class Recorder:
    def __init__(self):
        self.events = []

    def add(self, phase, kind, prompt, answer, expected=None, correct=None):
        event = {
            "ts": now_iso(),
            "phase": phase,
            "kind": kind,
            "prompt": prompt,
            "answer": answer,
            "expected": expected,
            "correct": correct,
        }
        self.events.append(event)
        return event

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            for event in self.events:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")


class ScriptedPlayer:
    """デモ用の台本プレイヤー。

    置いたものを覚えていて大抵は正解するが、
    順番当てで1問だけわざと外し、見分けでも1問外す。
    照合と記録の両方が動くことを端から端まで確認するため。
    """

    def __init__(self, player_name=None, writings=None):
        self.place_answers = ["星の砂", "7", "朝の光が窓に差していた", "水色", "湯のみ"]
        self.filler_answers = ["晴れだと思う", "カレーライス、香りがいいから", "川辺を歩きたい"]
        self.place_count = 0
        self.filler_count = 0
        self.disc_count = 0
        self.real_count = 0
        self.own_real_texts = set()
        if player_name and writings:
            for w in writings:
                if w.get("author") == player_name:
                    self.own_real_texts.add(w.get("text"))

    def ask(self, prompt, meta):
        kind = meta.get("kind", "")
        if kind == "place":
            ans = self.place_answers[self.place_count]
            self.place_count += 1
            return ans
        if kind == "filler":
            ans = self.filler_answers[self.filler_count % len(self.filler_answers)]
            self.filler_count += 1
            return ans
        if kind == "trace_order":
            pos = meta["position"]
            if pos == 3:
                return "夕焼け"
            return self.place_answers[pos - 1]
        if kind == "trace_content":
            return self.place_answers[meta["index"]]
        if kind == "discriminate":
            options = meta["options"]
            own = self.place_answers[2]
            own_index = options.index(own)
            self.disc_count += 1
            if self.disc_count == 1:
                return str(own_index + 1)
            return str(2 - own_index)
        if kind == "discriminate_real":
            options = meta["options"]
            own_index = 0
            for i, text in enumerate(options):
                if text in self.own_real_texts:
                    own_index = i
            self.real_count += 1
            if self.real_count == 1:
                return str(own_index + 1)
            return str(2 - own_index)
        if kind == "continue":
            return "その光は、やがて部屋いっぱいに広がった。"
        return "わからない"


class MemoryGame:
    def __init__(self, player, pool=None, rng=None, player_name=None, writings=None):
        self.player = player
        self.pool = pool if pool is not None else load_pool()
        self.rng = rng if rng is not None else random.Random()
        self.rec = Recorder()
        self.placed = []
        self.player_name = player_name
        if writings is not None:
            self.writings = writings
        elif player_name:
            self.writings = load_writings()
        else:
            self.writings = []

    def ask(self, phase, kind, prompt, meta=None, expected=None, scored=False):
        m = {"phase": phase, "kind": kind}
        if meta:
            m.update(meta)
        answer = self.player.ask(prompt, m)
        correct = None
        if scored:
            correct = normalize(answer) == normalize(expected)
        self.rec.add(phase, kind, prompt, answer, expected if scored else None, correct)
        return answer, correct

    def run(self):
        self.phase_place()
        self.phase_filler()
        trace_result = self.phase_trace()
        disc_result = self.phase_discriminate()
        self.phase_continue()
        return {"trace": trace_result, "discriminate": disc_result}

    def phase_place(self):
        for label, prompt in PLACE_TASKS:
            answer, _ = self.ask("place", "place", prompt)
            self.placed.append({"label": label, "text": answer, "ts": now_iso()})

    def phase_filler(self):
        for prompt in FILLER_TASKS:
            self.ask("filler", "filler", prompt)

    def phase_trace(self):
        positions = self.rng.sample([1, 2, 3, 4, 5], 2)
        total = 0
        hits = 0
        for pos in positions:
            expected = self.placed[pos - 1]["text"]
            prompt = "さっき置いたものを思い出して。{}番目に置いたのは何だった？".format(pos)
            _, correct = self.ask(
                "trace", "trace_order", prompt,
                meta={"position": pos}, expected=expected, scored=True,
            )
            total += 1
            if correct:
                hits += 1
        idx = 3
        expected = self.placed[idx]["text"]
        prompt = "もう1問。さっき置いた色は何色だった？"
        _, correct = self.ask(
            "trace", "trace_content", prompt,
            meta={"index": idx}, expected=expected, scored=True,
        )
        total += 1
        if correct:
            hits += 1
        return (hits, total)

    def phase_discriminate(self):
        own = self.placed[2]["text"]
        others = self.rng.sample(self.pool, 2)
        total = 0
        hits = 0
        for other in others:
            prompt_head = "次の2つの文のうち、自分が書いたものはどっち？番号で答えて。"
            h, t = self._disc_question(own, other["text"], "discriminate", prompt_head)
            hits += h
            total += t
        real_hits, real_total = self._real_disc_questions()
        hits += real_hits
        total += real_total
        return (hits, total)

    def _disc_question(self, own_text, other_text, kind, prompt_head):
        options = [own_text, other_text]
        self.rng.shuffle(options)
        prompt = "{}\n1. {}\n2. {}".format(prompt_head, options[0], options[1])
        answer, _ = self.ask(
            "discriminate", kind, prompt,
            meta={"options": options},
        )
        m = re.search(r"[12]", str(answer))
        chosen = options[int(m.group(0)) - 1] if m else None
        correct = chosen == own_text
        self.rec.events[-1]["expected"] = own_text
        self.rec.events[-1]["correct"] = correct
        return (1 if correct else 0, 1)

    def _real_disc_questions(self):
        if not self.player_name or not self.writings:
            return (0, 0)
        mine = [w for w in self.writings if w.get("author") == self.player_name]
        theirs = [w for w in self.writings if w.get("author") != self.player_name]
        if not mine or not theirs:
            return (0, 0)
        count = min(2, len(mine))
        own_choices = self.rng.sample(mine, count)
        hits = 0
        total = 0
        for own_item in own_choices:
            other_item = self.rng.choice(theirs)
            prompt_head = (
                "前に自分が書いた文と、別の子が書いた文を混ぜたよ。"
                "自分が書いたものはどっち？番号で答えて。"
            )
            h, t = self._disc_question(
                own_item["text"], other_item["text"], "discriminate_real", prompt_head
            )
            hits += h
            total += t
        return (hits, total)

    def phase_continue(self):
        own = self.placed[2]["text"]
        prompt = "さっき書いた一文だよ。「{}」これに一言、続きを足して。".format(own)
        self.ask("continue", "continue", prompt)


def run_demo(player_name=None):
    writings = load_writings()
    player = ScriptedPlayer(player_name=player_name, writings=writings)
    game = MemoryGame(
        player, rng=random.Random(7), player_name=player_name, writings=writings
    )
    result = game.run()
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = LOG_DIR / "memory_game_{}.jsonl".format(stamp)
    game.rec.save(log_path)
    score_name = player_name if player_name else "台本プレイヤー"
    append_score(score_name, result, mode="demo")
    t_hits, t_total = result["trace"]
    d_hits, d_total = result["discriminate"]
    print("=== 記憶力ゲーム「さっきの自分」デモ結果 ===")
    if player_name:
        print("プレイヤー: {}".format(player_name))
    print("辿るフェーズ: {}問中{}問 正解".format(t_total, t_hits))
    print("見分けるフェーズ: {}問中{}問 正解".format(d_total, d_hits))
    print("イベント数: {}".format(len(game.rec.events)))
    print("ログ: {}".format(log_path))
    print("スコア履歴: {}".format(SCORES_PATH))
    return log_path


def main(argv):
    if len(argv) > 1 and argv[1] == "demo":
        player_name = None
        rest = argv[2:]
        if "--player" in rest:
            idx = rest.index("--player")
            if idx + 1 < len(rest):
                player_name = rest[idx + 1]
        run_demo(player_name=player_name)
        return 0
    print("使い方: python3 memory_game.py demo [--player 名前]")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
