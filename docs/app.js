"use strict";
/* 東方の迷宮tri データベース — 静的 SPA。データは data/*.json (tools/extract.py で生成) */

const FILES = ["characters", "enemies", "enemySpells", "learnables", "training", "commonActions", "buffs", "items", "equips", "meta", "patches"];
const D = {};
let lang = localStorage.getItem("lang") || "ja";
const app = document.getElementById("app");
const pop = document.getElementById("pop");

// ------------------------------------------------------------ util
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const L = (o) => (o ? (lang === "en" ? o.en || o.ja : o.ja || o.en) || "" : "");
const tr = (ja, en) => (lang === "en" ? en : ja);  // サイト独自の文言
const term = (ja) => (lang === "en" && D.meta?.terms?.[ja]) || ja;  // ゲーム用語 → ゲーム内の英語表記 (meta.terms)
const h = (strings, ...vals) => strings.reduce((a, s, i) => a + s + (i < vals.length ? vals[i] ?? "" : ""), "");
const canon = (name) => { const m = /「(.{2,}?)」/.exec(name); return m ? m[1] : name.replace(/^「|」$/g, ""); };
const baseOf = (name) => name.split(/[:：]/)[0].replace(/[＋+]+$/, "").trim();

// ゲームのアイコン (img/icon/*.png, Party/ElemIcon.png から切り出し)
const ICON = { HP: "hp", MP: "mp", TP: "tp", 攻撃: "atk", 防御: "def", 魔力: "mag", 精神: "mnd", 敏捷: "spd", 命中: "acc", 回避: "eva",
  炎: "fire", 氷: "ice", 風: "wind", 然: "nature", 魔: "magic", 霊: "spirit", 冥: "dark", 物: "phys", 無: "none",
  猛毒: "poison", 麻痺: "paralyze", 鈍重: "heavy", 衝撃: "shock", 恐怖: "terror", 沈黙: "silence", 即死: "death", 低下: "debuff" };
const ico = (k, cls = "ico") => (ICON[k] ? `<img class="${cls}" src="img/icon/${ICON[k]}.png" alt="${k}" onerror="this.remove()">` : "");
function elChips(els) { return (els || []).map((e) => `<span class="el el-${e}">${ico(e)}${term(e)}</span>`).join(""); }
const ELEMS = ["炎", "氷", "風", "然", "魔", "霊", "冥", "物", "無"], AILS = ["猛毒", "麻痺", "鈍重", "衝撃", "恐怖", "沈黙", "即死", "低下"];
// 装備の耐性をアイコン付きで圧縮表示 (全属性・全異常が同値ならまとめる)
function resChips(stats, keys) {
  const r = Object.fromEntries(Object.entries(stats).filter(([k]) => k.endsWith("耐性") && keys.includes(k.replace("耐性", ""))).map(([k, v]) => [k.replace("耐性", ""), v]));
  const out = [];
  const group = (keys, label) => {
    const v = r[keys[0]];
    if (v && keys.every((k) => r[k] === v)) { out.push(`<span class="rc all" title="${label}">${label}<b>${v}</b></span>`); keys.forEach((k) => delete r[k]); }
  };
  if (keys === ELEMS) group(ELEMS, tr("全属性", "All Elem.")); else group(AILS.slice(0, 7), tr("全異常", "All Ail."));
  for (const [k, v] of Object.entries(r)) out.push(`<span class="rc" title="${term(k + "耐性")}">${ico(k)}<b>${v}</b></span>`);
  return out.length ? `<div class="rcs">${out.join("")}</div>` : "";
}

const buffIndex = new Map();
function buffDesc(name) {
  if (buffIndex.has(name)) return buffIndex.get(name);
  const k = name.replace(/[\d.%％]+.*$/, "").replace(/\/.*$/, "").replace(/(上昇|低下)$/, "$1");
  return buffIndex.get(k) || buffIndex.get(name.split("/")[0]) || null;
}
function decorate(text) {
  // [バフ名] にツールチップ
  return esc(text).replace(/\[([^\]]+)\]/g, (m, n) => {
    const b = buffDesc(n);
    return b ? `<span class="buff" data-tip="b:${esc(n)}">[${n}]</span>` : `<span class="buff">[${n}]</span>`;
  });
}

// ------------------------------------------------------------ 出どころ (スペル・スキルの使用者)
// ツールチップやスペルカードの右上に ID の代わりに表示する。D.src: ID → [{name, href}] (boot で構築)
const SRC_LIMIT = 2;
function srcList(id) { return D.src?.get(id) || []; }
function srcText(id) {
  const l = srcList(id);
  if (!l.length) return esc(`#${id}`);
  const more = l.length > SRC_LIMIT ? tr(` 他${l.length - SRC_LIMIT}`, ` +${l.length - SRC_LIMIT}`) : "";
  return esc(l.slice(0, SRC_LIMIT).map((x) => L(x.name)).join(" / ") + more);
}
function srcHtml(id) {
  const l = srcList(id);
  if (!l.length) return esc(`#${id}`);
  const shown = l.slice(0, SRC_LIMIT).map((x) => `<a href="${x.href}">${esc(L(x.name))}</a>`).join(" / ");
  const rest = l.slice(SRC_LIMIT);
  return shown + (rest.length ? ` <span title="${esc(rest.map((x) => L(x.name)).join("\n"))}">${tr(`他${rest.length}`, `+${rest.length}`)}</span>` : "");
}
function buildSources() {
  const m = new Map(), add = (id, name, href) => {
    const l = m.get(id) || m.set(id, []).get(id);
    if (!l.some((x) => x.href === href)) l.push({ name, href });
  };
  // 固有 → 共通扱いでツリーに載っているキャラ の順 (shared は他キャラのツリーにも載っているもの)
  for (const pass of [false, true]) for (const c of D.characters)
    for (const s of [...c.spells, ...c.skills]) if (!!s.shared === pass && !(pass && m.has(s.id))) add(s.id, c.name, `#/char/${c.id}`);
  for (const s of D.learnables) add(s.id, { ja: "習得スペル", en: "Learnable Spell" }, "#/learn");
  for (const s of D.training.skills) add(s.id, { ja: "鍛練", en: "Training" }, "#/training");
  for (const s of D.commonActions) add(s.id, { ja: "共通行動", en: "Common Action" }, "#/");
  for (const e of D.enemies) for (const id of e.spellIds || []) if (!D.commonActions.some((a) => a.id === id)) add(id, e.name, `#/enemy/${e.id}`);
  return m;
}

// ------------------------------------------------------------ popup (ツールチップ)
const tipReg = new Map();
function tipCard({ kind, kc = "", title, id = "", meta = [], body = "", extra = "" }) {
  const src = id ? srcText(id) : "";
  return `<div class="tip ${kc}"><div class="tip-head">${kind ? `<span class="tip-kind">${esc(kind)}</span>` : ""}
    <span class="tip-title">${title}</span>${src ? `<span class="tip-id">${src}</span>` : ""}</div>
    ${meta.length ? `<div class="tip-meta">${meta.map((m) => `<span>${m}</span>`).join("")}</div>` : ""}
    ${extra ? `<div class="tip-sec">${extra}</div>` : ""}${body ? `<div class="tip-body">${body}</div>` : ""}</div>`;
}
function spellTip(s) {
  const meta = [`MP <b>${s.mp || 0}</b>`];
  if (s.range) meta.push(esc(rangeText(s.range)));
  if (s.element?.length) meta.push(elChips(s.element));
  return tipCard({ kind: s.cat ? term(s.cat) : tr("スペル", "Spell"), kc: "k-spell", title: esc(L(s.name)), id: s.id, meta,
    extra: spellFacts(s, true), body: L(s.desc) ? decorate(L(s.desc)) : "" });
}
function skillTip(k) {
  return tipCard({ kind: k.id >= 7000 ? tr("鍛練", "Training") : tr("スキル", "Skill"), kc: "k-skill", title: esc(L(k.name)), id: k.id, meta: [`${tr("コスト", "Cost")} <b>${k.cost}</b>`],
    body: decorate(L(k.desc)) });
}
function buffTip(n) {
  const b = buffDesc(n);
  return b && tipCard({ kind: tr("効果", "Effect"), kc: "k-buff", title: esc(L(b.name) || n), body: esc(L(b.desc)) });
}
function tipHtml(key) {
  if (key.startsWith("b:")) return buffTip(key.slice(2));
  if (key.startsWith("s:")) { const s = D.spellById.get(+key.slice(2)); return s && spellTip(s); }
  if (key.startsWith("k:")) { const k = D.skillById.get(+key.slice(2)); return k && skillTip(k); }
  return tipReg.get(key);
}
function showTip(el) {
  const html = tipHtml(el.dataset.tip);
  if (!html) return;
  pop.innerHTML = html;
  pop.hidden = false;
  const r = el.getBoundingClientRect(), pw = pop.offsetWidth, ph = pop.offsetHeight;
  const left = Math.max(8, Math.min(r.left, innerWidth - pw - 12));
  const top = r.bottom + 8 + ph > innerHeight - 8 ? Math.max(8, r.top - ph - 8) : r.bottom + 8;
  pop.style.left = left + "px"; pop.style.top = top + "px";
  requestAnimationFrame(() => pop.classList.add("show"));
}
function hideTip() { pop.classList.remove("show"); pop.hidden = true; }

// ------------------------------------------------------------ スペル基本効果
// exe のスペル詳細表示処理 (バフIDごとに書式を切り替え) を再現。e = {buff, name, value, sub, rate, cond}
const FX = (() => {
  const r = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);
  const g = {
    val: [0x13, 0x50, 0x51, 0x5b, 0x5c, 0x12c, 0x12f, 0x134, 0x135, 0x143, 0x146, 0x147, 0x148, 0x14a, 0x14b, 0x14d, 0x14e, 0x151, 0x158, 0x15b,
      0x15e, 0x160, 0x161, 0x162, 0x165, 0x166, 0x169, 0x16c, 0x16d, 0x16e, 0x16f, 0x172, 0x174, 0x175, 0x176, 0x177, 0x178, 0x179, 0x184, 0x185,
      0x186, 0x187, 0x188, 0x18c, 0x18d, 0x18e, 0x191, 0x192, 0x193, 0x198, 0x1a2, 0x1a3, 0x1a4, 0x1a7, 0x1a8, 0x1a9, 0x1aa, 0x1ab, 0x1ac, 0x1bd,
      0x1c4, 0x1c7, 0x1ca, 0x1cb, 0x1cf, 0x384, 0x3e3],
    valTurn: [0x12d, 0x131, 0x132, 0x133, 0x140, 0x144, 0x145, 0x149, 0x14c, 0x14f, 0x15a, 0x15f, 0x163, 0x164, 0x167, 0x168, 0x16b, 0x170, 0x171,
      0x173, 0x17b, 0x17d, 0x17e, 0x17f, 0x190, 0x195, 0x19a, 0x19b, 0x19c, 0x19d, 0x1b3, 0x1c3, 0x1c8, 0x1c9, 0x1cd, 0x1ce],
    pct: [0x199],
    valPerTurn: [0x55, 0x57],
    pctPerTurn: [0x56, 0x58, 0x70, 0x71, 0x72, 0x10e, 0x10f, 0x141, 0x142, ...r(0x1ae, 0x1b1)],
    pctPerTimes: [0x6f, 0x76, 0x80],
    signPctTimes: [89, 90, 109, 110],
    times: [0x5e, 0x61, 0x63, 0x68],
    turns: [0x5d, 0x62, 0x12e],
    nameOnly: r(0x136, 0x13f),
    stat: [...r(40, 46), 49, ...r(50, 56), 59],
    elem: r(60, 68),
    ail: r(10, 16),
  };
  const m = new Map();
  for (const [k, ids] of Object.entries(g)) for (const id of ids) m.set(id, k);
  return m;
})();
function fxText(e) {
  const en = lang === "en", n = ico(e.name.ja) + esc(L(e.name)), v = e.value, s = e.sub;
  const up = en ? " Up" : "上昇", down = en ? " Down" : "低下";
  const T = (x) => (en ? ` ${x} turn${x === 1 ? "" : "s"}` : `${x}ターン`), N = (x) => (en ? ` ${x} time${x === 1 ? "" : "s"}` : `${x}回`);
  const rate = (x) => (e.var?.[2] ? (en ? "variable" : "可変") : x >= 10000 ? (en ? "guaranteed" : "必中") : `${x}%`);
  if (e.var?.[0]) {
    // 効果量が使用者側の値で実行時に決まるもの
    const neg = e.var[0] < 0, amt = `<b title="${en ? "Determined at runtime by the caster" : "使用者側の値により実行時に決定"}">${en ? "variable" : "可変"}</b>`;
    const r = e.rate && e.rate < 10000 ? `<span class="muted"> / ${tr("付与率", "chance")}</span> <b>${rate(e.rate)}</b>` : "";
    return ["stat", "elem"].includes(FX.get(e.buff)) ? `${n}${neg ? down : up} ${amt}${neg ? r : ""}` : `${n} ${amt}${r}`;
  }
  switch (FX.get(e.buff)) {
    case "ail": return [13, 16].includes(e.buff) ? `${n} <b>${rate(e.rate)}</b>` : `${n} <b>${v}</b><span class="muted"> / ${tr("付与率", "chance")}</span> <b>${rate(e.rate)}</b>`;
    case "stat": return v < 0 ? `${n}${down} <b>${-v}%</b><span class="muted"> / ${tr("付与率", "chance")}</span> <b>${rate(e.rate)}</b>` : `${n}${up} <b>${v}%</b>`;
    case "elem": return v < 0 ? `${n}${down} <b>${-v}</b><span class="muted"> / ${tr("付与率", "chance")}</span> <b>${rate(e.rate)}</b>` : `${n}${up} <b>${v}</b>`;
    case "signPctTimes": return `${n} <b>${v >= 0 ? "+" : ""}${v}%</b> / ${N(s)}`;
    case "val": return `${n} <b>${v}</b>`;
    case "valTurn": return `${n} <b>${T(v)}</b>`;
    case "pct": return `${n} <b>${v}%</b>`;
    case "valPerTurn": return `${n} <b>${v}</b> / ${T(s)}`;
    case "pctPerTurn": return `${n} <b>${v}%</b> / ${T(s)}`;
    case "pctPerTimes": return `${n} <b>${v}%</b> / ${N(s)}`;
    case "times": return `${n} / ${N(s)}`;
    case "turns": return `${n} / ${T(s)}`;
    case "nameOnly": return n;
    default: return `${n} <b>${v}</b>${e.rate && e.rate < 10000 ? `<span class="muted"> / ${tr("付与率", "chance")}</span> <b>${rate(e.rate)}</b>` : ""}`;
  }
}
function condText(c) {
  if (c.type === "skill") {
    const n = L(c.name), q = /^[「『]/.test(n);
    return tr(`スキル ${q ? "" : "「"}${n}${q ? "" : "」"} 習得時${c.own ? "" : "（他キャラのスキル）"}`, `With skill "${n}"${c.own ? "" : " (another character's skill)"}`);
  }
  if (c.type === "enemy") return tr("敵が使用した場合", "When used by an enemy");
  if (c.type === "player") return tr("味方が使用した場合", "When used by an ally");
  return tr("特定条件時", "Under specific conditions");
}
// 基本効果 + 条件付き効果。条件付きは「条件を満たした時の値」を通常と同じ書式・別色で出し、ホバーで条件を表示する。
// プレイヤーのスペル (cat あり) では「敵が使用した場合」の分岐は表示しない。
function fxList(s) {
  const isPlayer = !!s.cat;
  const conds = (s.condEffects || []).filter((g) => !(isPlayer && g.cond.some((c) => c.type === "enemy")));
  const base = s.effects || [];
  if (!base.length && !conds.length) return "";
  const cur = new Map(base.map((e) => [e.buff, e]));
  const lines = base.map((e) => `<li>${buffLink(e)}</li>`);
  conds.forEach((g, gi) => {
    for (const ch of g.changes) {
      const prev = cur.get(ch.buff);
      const v = prev ? [prev.value, prev.sub, prev.rate] : [0, 0, 0];
      const nv = v.map((x, f) => {
        const cp = ch.copy?.[f], src = cp && cur.get(cp[0]);  // 別バフの値を写す
        let y = cp ? (src ? [src.value, src.sub, src.rate][cp[1]] : 0) : ch.set[f] != null ? ch.set[f] : x; if (ch.mul && ch.mul[f] !== 1) y = Math.trunc(y * ch.mul[f] + Math.sign(y) * 1e-6); return y + ch.add[f]; });
      const e = { buff: ch.buff, name: ch.name, value: nv[0], sub: nv[1], rate: nv[2], var: prev?.var };
      cur.set(ch.buff, e);
      const removed = nv.every((x) => x === 0);
      const key = `c:${s.id}:${ch.buff}:${gi}`;
      // 効果の説明カードに条件を帯で添える (ホバー対象を1つにするため同じツールチップにまとめる)
      const bd = buffDesc(L(ch.name));
      tipReg.set(key, tipCard({ kind: tr("条件付き効果", "Conditional Effect"), kc: "k-cond", title: esc(L(bd?.name) || L(ch.name)),
        extra: `<div class="tip-cond"><span>${tr("発動条件", "Condition")}</span>${esc(g.cond.map(condText).join(tr(" かつ ", " and ")))}</div>`,
        body: bd ? esc(L(bd.desc)) : "" }));
      lines.push(`<li class="cond" data-tip="${key}">${removed ? `<s>${esc(L(ch.name))}</s>` : fxText(e)}</li>`);
    }
  });
  return `<ul class="fx">${lines.join("")}</ul>`;
}
const buffLink = (e) => (buffDesc(L(e.name)) ? `<span class="buff-fx" data-tip="b:${esc(L(e.name))}">${fxText(e)}</span>` : fxText(e));

// ------------------------------------------------------------ spell card
function powerText(p) {
  if (!p) return "";
  const parts = Object.entries(p.stats).map(([k, v]) => `${ico(k)}${esc(term(k))} ${v}%`);
  return parts.join(" + ") || "—";
}
const rangeText = (r) => term(r.label) + (r.mod ? tr(`（${r.mod}※）`, ` ${term(r.mod)}※`) : "");
function spellFacts(s, compact = false) {
  const rows = [];
  if (!compact) {
    rows.push([term("消費MP"), s.mp || 0]);
    rows.push([tr("範囲", "Target"), s.range ? rangeText(s.range) : ""]);
    if (s.element?.length) rows.push([tr("属性", "Element"), elChips(s.element)]);
  }
  if (s.effects?.length || s.condEffects?.length) rows.push([tr("基本効果", "Basic Effects"), fxList(s)]);
  if (s.power) rows.push([s.power.kind === "heal" ? tr("回復依存", "Restoration POW") : tr("威力(能力依存)", "Attack POW"), powerText(s.power)]);
  if (s.defense) rows.push([tr("敵側防御効果", "Guard Factor"), Object.entries(s.defense).map(([k, v]) => `${ico(k)}${esc(term(k))} ${v}%`).join(" + ")]);
  if (s.rate) rows.push([s.power?.kind === "heal" ? tr("回復倍率", "Heal Multiplier") : tr("ダメ倍率", "Damage Multiplier"), `${s.rate}%`]);
  if (s.hit) rows.push([term("命中補正"), s.hit >= 10000 ? term("必中") : (s.hit > 0 ? "+" : "") + s.hit]);
  if (s.delay) rows.push([term("発動後行動値"), s.delay < 0 ? "—" : s.delay]);
  const cond = [];
  if (s.ct) cond.push(tr(`発動後${s.ct}ターン再使用不能`, `Cooldown of ${s.ct} turn${s.ct === 1 ? "" : "s"} after use`));
  if (s.turnMultiple) cond.push(tr(`行動回数が${s.turnMultiple}の倍数時にのみ発動可能`, `Turn counter must be a multiple of ${s.turnMultiple}`));
  if (s.turnMin) cond.push(tr(`行動回数が${s.turnMin}以上の時にのみ発動可能`, `Turn counter must be ${s.turnMin} or higher`));
  if (s.turnCost) cond.push(s.turnCost >= 99 ? tr("発動後に行動回数を全消費", "Resets turn counter after use") : tr(`発動時に行動回数を${s.turnCost}消費`, `Lowers turn counter by ${s.turnCost} upon use`));
  if (cond.length) rows.push([tr("制限", "Restrictions"), cond.join("<br>")]);
  if (s.tp) rows.push([term("消費TP"), s.tp]);
  if (s.drate && (s.drate[0] !== 95 || s.drate[1] !== 105) && s.power) rows.push([tr("乱数幅", "Variance"), `${s.drate[0]}〜${s.drate[1]}%`]);
  if (s.cost) rows.push([tr("取得コスト", "Cost"), `${s.cost} pts`]);
  if (!rows.length) return "";
  return `<dl class="kv">${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>`;
}
function spellCard(s, opts = {}) {
  const ups = opts.upgrades || [];
  return h`<div class="spell" id="sp-${s.id}" data-sid="${s.id}">
    <div class="head">${s.cat ? `<span class="chip cat-${s.cat}">${term(s.cat)}</span>` : ""}
      <span class="name">${esc(L(s.name))}</span>${s.shared ? `<span class="chip">${tr("共通", "Shared")}</span>` : ""}
      <span class="id" title="#${s.id}">${srcHtml(s.id)}</span></div>
    ${spellFacts(s)}
    ${L(s.desc) ? `<div class="desc">${decorate(L(s.desc))}</div>` : ""}
    ${s.condition ? `<div class="desc"><b>${tr("習得条件", "Unlock")}:</b> ${esc(L(s.condition))}</div>` : ""}
    ${ups.length ? `<div class="upgrades"><span class="muted small">${tr("強化スキル", "Upgrade Skills")}</span><ul>${ups.map((u) =>
      `<li><a href="javascript:void 0" data-jump="sk-${u.id}">${esc(L(u.name).split(/[:：]/).slice(1).join(":") || L(u.name))}</a>
       <span class="muted small">(${u.cost}pt)</span> — ${decorate(L(u.desc))}</li>`).join("")}</ul></div>` : ""}
  </div>`;
}

// ------------------------------------------------------------ pages
function pageHome() {
  const c = D.characters, sp = c.reduce((a, x) => a + x.spells.length, 0), sk = c.reduce((a, x) => a + x.skills.length, 0);
  const card = (href, t, sub) => `<a class="card" href="${href}"><div class="t">${t}</div><div class="s">${sub}</div></a>`;
  return h`<h1>${tr("東方の迷宮tri データベース", "Labyrinth of Touhou Tri Database")}</h1>
  <div class="grid" style="margin-top:16px">
    ${card("#/chars", tr("キャラクター", "Characters"), tr(`${c.length}人 / スペル${sp} / スキル${sk}`, `${c.length} characters / ${sp} spells / ${sk} skills`))}
    ${card("#/enemies", tr("敵", "Enemies"), tr(`${D.enemies.length}種（能力値・耐性・ドロップ）`, `${D.enemies.length} (stats, resistances, drops)`))}
    ${card("#/bosses", tr("ボス行動パターン", "Boss Patterns"), tr(`${D.bosses.length}体`, `${D.bosses.length} bosses`))}
    ${card("#/equips", tr("装備", "Equipment"), tr(`サブ装備${D.equips.sub.length} / メイン装備${D.equips.main.length}`, `${D.equips.sub.length} sub / ${D.equips.main.length} main`))}
    ${card("#/drops", tr("ドロップテーブル", "Drop Table"), tr("敵×アイテム", "Enemies × items"))}
    ${card("#/learn", tr("習得スペル", "Learnable Spells"), tr(`${D.learnables.length}種`, `${D.learnables.length} spells`))}
    ${card("#/training", tr("鍛練ツリー", "Training Tree"), tr(`${D.training.skills.length}スキル`, `${D.training.skills.length} skills`))}
    ${card("#/buffs", tr("バフ・状態異常", "Buffs & Ailments"), tr(`${D.buffs.length}件`, `${D.buffs.length} entries`))}
    ${card("#/patches", tr("パッチノート", "Patch Notes"), tr(`${D.patches.length}版 / 最新 ver${D.patches[0]?.ver || "-"}`, `${D.patches.length} versions / latest ver${D.patches[0]?.ver || "-"}`))}
    ${card("#/about", tr("凡例・注意事項", "Notes & Legend"), tr("数値の読み方", "How to read the numbers"))}
  </div>
  <h2>${tr("共通行動", "Common Actions")}</h2><div class="spells">${D.commonActions.map((s) => spellCard(s)).join("")}</div>`;
}

function pageChars() {
  return h`<h1>${tr("キャラクター", "Characters")}</h1>
  <div class="toolbar"><input id="f" placeholder="${tr("名前で絞り込み", "Filter by name")}"></div>
  <div class="grid" id="list">${D.characters.map((c) => h`<a class="card chara-card" href="#/char/${c.id}" data-q="${esc(L(c.name) + L(c.fullName) + L(c.className))}">${charaThumb(c.id)}
    <div class="s">No.${c.id} ${esc(L(c.className))}</div><div class="t">${esc(L(c.fullName))}</div>
    <div class="s">${tr(`スペル${c.spells.length} / スキル${c.skills.length}`, `${c.spells.length} spells / ${c.skills.length} skills`)}</div></a>`).join("")}</div>`;
}

function groupSkills(c) {
  // スペル強化スキルをスペルに紐付け、残りはパッシブとしてベース名でまとめる
  const spellByCanon = new Map(c.spells.map((s) => [canon(s.name.ja), s]));
  const ups = new Map(), passive = [];
  for (const k of c.skills) {
    const b = baseOf(k.name.ja), sp = spellByCanon.get(canon(b));
    if (sp && b !== k.name.ja) { (ups.get(sp.id) || ups.set(sp.id, []).get(sp.id)).push(k); }
    else passive.push(k);
  }
  const groups = [];
  for (const k of passive) {
    const b = baseOf(k.name.ja);
    let g = groups.find((x) => x.base === b);
    if (!g) groups.push((g = { base: b, items: [] }));
    g.items.push(k);
  }
  return { ups, groups };
}

function treeView(nodes, lookup, opts = {}) {
  const W = 124, H = 64, cols = Math.max(...nodes.map((n) => n.col)) + 1, rows = Math.max(...nodes.map((n) => n.row)) + 1;
  const pos = new Map(nodes.map((n) => [n.id, n]));
  const cx = (n) => n.col * W + 56, cy = (n) => n.row * H + 26;
  const lines = [];
  for (const n of nodes) for (const r of n.req) {
    const p = pos.get(r); if (!p) continue;
    lines.push(`<line data-a="${r}" data-b="${n.id}" x1="${cx(p)}" y1="${cy(p)}" x2="${cx(n)}" y2="${cy(n)}"/>`);
  }
  // 強化関係: 「X」:… / X＋ は X を強化する。同じ強化元を持つノード群をファミリーとしてホバー時に色分けハイライト
  const famKey = (s) => canon(baseOf(s.name.ja));
  const isUpgrade = (nm) => /[:：]|[＋+]$|^「[^」]+」./.test(nm.trim()); // 「X」:… / X＋ / 「X」… は強化スキル
  const famCount = new Map();
  for (const n of nodes) { const s = lookup(n.id); if (s) famCount.set(famKey(s), (famCount.get(famKey(s)) || 0) + 1); }
  const boxes = nodes.map((n) => {
    const s = lookup(n.id); if (!s) return "";
    const fk = famKey(s), fam = famCount.get(fk) > 1
      ? ` data-fam="${esc(fk)}" data-role="${isUpgrade(s.name.ja) ? "up" : "root"}"` : "";
    const full = L(s.name), parts = full.split(/[:：]/);
    const label = parts.length > 1 ? `<span class="k">${esc(parts[0])}</span>${esc(parts.slice(1).join(":"))}` : esc(full);
    const isSpell = n.id < 2000 && !opts.training;
    const key = `n:${opts.training ? "t" : ""}${n.id}`;
    tipReg.set(key, isSpell ? spellTip(s) : tipCard({
      kind: opts.training ? tr("鍛練", "Training") : tr("スキル", "Skill"), kc: "k-skill",
      title: parts.length > 1 ? `<span class="tip-pre">${esc(parts[0])}</span>${esc(parts.slice(1).join(":"))}` : esc(full),
      id: n.id, meta: [s.cost != null ? `${tr("取得コスト", "Cost")} <b>${s.cost}</b> pt` : "", s.shared ? tr("他キャラと共通", "Shared with other characters") : ""].filter(Boolean),
      body: decorate(L(s.desc)) }));
    return `<div class="node${isSpell ? " spell-node" : ""}${s.shared ? " shared" : ""}" data-id="${n.id}"${fam} data-jump="${isSpell ? "sp" : "sk"}-${n.id}"
      data-tip="${key}" style="left:${n.col * W}px;top:${n.row * H}px">${label}<span class="c">${s.cost ?? ""}</span></div>`;
  }).join("");
  return `<div class="tree-wrap"><div class="tree" style="width:${cols * W}px;height:${rows * H}px">
    <svg width="${cols * W}" height="${rows * H}">${lines.join("")}</svg>${boxes}</div></div>`;
}

const skillHead = () => `<th>${tr("スキル", "Skill")}</th><th class="nowrap">${tr("コスト", "Cost")}</th><th>${tr("効果", "Effect")}</th>`;
// 前後ページへのナビ (区切り線付きのボタン群)
function pageNav(prev, next, kind) {
  const a = (x, dir) => x ? `<a class="pn-${dir}" href="#/${kind}/${x.id}"><span class="pn-lbl">${dir === "prev" ? tr("← 前", "← Prev") : tr("次 →", "Next →")}</span>${esc(L(x.name))}</a>`
    : `<span class="pn-${dir} pn-off"><span class="pn-lbl">${dir === "prev" ? tr("← 前", "← Prev") : tr("次 →", "Next →")}</span>—</span>`;
  return `<nav class="chara-nav">${a(prev, "prev")}${a(next, "next")}</nav>`;
}
function pageChar(id) {
  const i = D.characters.findIndex((c) => c.id === +id), c = D.characters[i];
  if (!c) return `<p>${tr("見つかりません", "Not found")}</p>`;
  const prev = D.characters[i - 1], next = D.characters[i + 1];
  const { ups, groups } = groupSkills(c);
  const all = new Map([...c.spells, ...c.skills].map((s) => [s.id, s]));
  const own = c.spells.filter((s) => !s.shared), shared = c.spells.filter((s) => s.shared);
  return h`<div class="chara-head"><div><div class="sub">No.${c.id} ${esc(L(c.className))}</div>
    <h1>${esc(L(c.fullName))}</h1></div>
    ${pageNav(prev, next, "char")}</div>
  <div class="chara-top">${imgTag(charaImg(c.id), "chara-img")}<div>
  <h3>${term("メイン装備")}</h3><table class="list"><tbody>${D.equips.main.filter((m) => m.char === c.id).map((m) => `<tr><td class="nowrap"><span class="chip">Rank${m.rank}</span> ${esc(L(m.name))}</td><td class="small"><span class="effs">${m.materials.map((x) => `<span class="eff">${matText(x)}</span>`).join("")}</span></td></tr>`).join("")}</tbody></table>
  </div></div>
  ${L(c.commentary) ? `<details><summary>${tr("キャラクター解説", "Character Commentary")}</summary><div class="commentary">${esc(L(c.commentary))}</div></details>` : ""}
  <h2>${tr("スペル", "Spells")} (${own.length})</h2>
  <div class="spells">${own.map((s) => spellCard(s, { upgrades: ups.get(s.id) })).join("")}</div>
  ${shared.length ? `<h3>${tr("ツリー上の共通スペル", "Shared Spells on the Tree")}</h3><div class="spells">${shared.map((s) => spellCard(s, { upgrades: ups.get(s.id) })).join("")}</div>` : ""}
  <h2>${tr("固有スキルツリー", "Unique Skill Tree")}</h2>
  <div class="legend">${tr(`<span>紫枠: スペル</span><span>点線枠: 他キャラと共通</span><span>右下: 取得コスト</span><span>線: 前提スキル</span><span>ホバー: <b class="lg-root">強化元</b> / <b class="lg-up">強化スキル</b></span><span>クリックで詳細へ移動</span>`,
    `<span>Purple: spell</span><span>Dashed: shared with others</span><span>Bottom right: cost</span><span>Lines: prerequisites</span><span>Hover: <b class="lg-root">base</b> / <b class="lg-up">upgrades</b></span><span>Click to jump to details</span>`)}</div>
  ${c.tree.length ? treeView(c.tree, (x) => all.get(x)) : `<p class="muted">${tr("ツリーデータなし", "No tree data")}</p>`}
  <h2>${tr("スキル一覧", "Skills")} (${c.skills.length})</h2>
  <table class="list"><thead><tr>${skillHead()}</tr></thead><tbody>
  ${groups.map((g) => g.items.map((k) => h`<tr id="sk-${k.id}"><td class="nowrap">${esc(L(k.name))}${k.shared ? ` <span class="chip">${tr("共通", "Shared")}</span>` : ""}</td>
      <td>${k.cost}</td><td class="desc-cell">${decorate(L(k.desc))}</td></tr>`).join("")).join("")}
  ${[...ups.entries()].map(([sid, list]) => h`<tr class="group"><td colspan="3">${tr(`${esc(L(all.get(sid).name))} の強化`, `Upgrades for ${esc(L(all.get(sid).name))}`)}</td></tr>
     ${list.map((k) => h`<tr id="sk-${k.id}"><td class="nowrap">${esc(L(k.name))}</td><td>${k.cost}</td><td class="desc-cell">${decorate(L(k.desc))}</td></tr>`).join("")}`).join("")}
  </tbody></table>`;
}

// ---- ボス
// 行動文の誤記で機械的に吸収できないもの: 技ID → 行動文での表記
const SPELL_ALIAS = { 1834: ["耐え難い極炎"] };  // 7061 地獄谷: 原文「耐え難い極炎」(正: 耐え難い極炎暑)
function bossKeys(b) {
  // 正式名由来のキー (rank 0) を、名前内の「」から抜き出したキー (rank 1) より優先する。
  // 例: 2059「反撃・「ハヌマーンの舞」」の内側「ハヌマーンの舞」は 2064 を指させる。
  const best = new Map();
  const put = (k, id, rank) => { if (k.length < 2) return; const o = best.get(k); if (!o || rank < o[1]) best.set(k, [id, rank]); };
  for (const id of b.spellIds) {
    const s = D.spellById.get(id); if (!s) continue;
    // 原文の「「 重複 (例: 2043)・」前の空白 (2068「インドラの雷 」) を吸収
    const n = L(s.name).replace(/「+/g, "「").replace(/\s+」/g, "」").trim();
    const bare = n.replace(/[「」]/g, "");
    const full = new Set([n, n.replace(/^「|」$/g, ""), bare, `「${bare}」`]);
    const part = new Set();
    for (const m of n.matchAll(/「(.{2,}?)」/g)) { part.add(m[0]); part.add(m[1]); }
    // 表記揺れ (例: スペル名「ダイアモンド」/ 行動文「ダイヤモンド」)
    // 「の」省略 (例: 術式の魔人経巻 / 行動文「術式魔人経巻」)
    const vary = (set) => { for (const k of [...set]) { set.add(k.replace(/ダイア/g, "ダイヤ")); set.add(k.replace(/ダイヤ/g, "ダイア")); if (/^[^の]{2,}の[^の]{2,}$/.test(k)) set.add(k.replace("の", ""));
      // 全角数字・全角空白 (アポロ１３ / 永夜返し　-明けの明星-)、鷺/鷲 の誤記 (片翼の白鷺)
      const h = k.replace(/[０-９]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0xfee0)).replace(/\u3000/g, " ");
      set.add(h); if (/鷺/.test(h)) set.add(h.replace(/鷺/g, "鷲")); } return set; };
    for (const k of vary(full)) put(k, id, 0);
    for (const k of vary(part)) put(k, id, 1);
    for (const k of SPELL_ALIAS[id] || []) put(k, id, 0);
  }
  return [...best].map(([k, [id]]) => [k, id]).sort((a, b) => b[0].length - a[0].length);
}
function linkSpells(text, keys) {
  let html = decorate(text);
  if (!keys.length) return html;
  const map = new Map(keys.map(([k, id]) => [esc(k), id]));
  const re = new RegExp([...map.keys()].map((k) => k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"), "g");
  // タグの中と [バフ名] は置換しない
  return html.split(/(<span class="buff"[^>]*>[^<]*<\/span>|<[^>]+>)/).map((part) => part.startsWith("<") ? part :
    part.replace(re, (m) => `<span class="sk" data-sid="${map.get(m)}" data-tip="s:${map.get(m)}">${m}</span>`)).join("");
}
// 行動パターン表: ターン | 分岐条件 | 行動。同じターンの分岐はターン列を rowspan でまとめ、ターンごとに区切り線。
function patternView(text, keys) {
  const rows = [];
  text.split(/\n\s*\n/).forEach((blk, bi) => {
    if (bi) rows.push({ type: "gap" });
    for (let ln of blk.split("\n")) {
      ln = ln.trim(); if (!ln) continue;
      if (ln.startsWith("■")) { rows.push({ type: "head", text: ln.slice(1) }); continue; }
      // 区切りの揺れ: 「……」「…」「---」、数値範囲 + 全角空白/コロン (例: 0~24　「…」, 0～4：…)
      let m = ln.split(/\s*(?:…+|-{3,})\s*/);
      if (m.length < 2) { const r = /^(\d+\s*[~～]\s*\d*)\s*[：:\u3000]\s*(.+)$/.exec(ln); if (r) m = [r[1], r[2]]; }
      if (ln.startsWith("※") || m.length < 2) { rows.push({ type: "note", text: ln }); continue; }
      const t = /^(\d+T(?:以降)?)(?:\s*[&＆]\s*(.+))?$/.exec(m[0]);
      rows.push({ type: "act", turn: t ? t[1] : "", cond: t ? t[2] || "" : m[0], act: m.slice(1).join(" … ") });
    }
  });
  // ■見出し・空行ブロックごとに独立したテーブルへ分割
  const secs = [{ head: null, rows: [] }];
  for (const r of rows) {
    const cur = secs[secs.length - 1];
    if (r.type === "gap") { if (cur.rows.length || cur.head) secs.push({ head: null, rows: [] }); continue; }
    if (r.type === "head") { if (cur.rows.length || cur.head) secs.push({ head: r.text, rows: [] }); else cur.head = r.text; continue; }
    cur.rows.push(r);
  }
  const table = (rs) => {
    const out = [];
    for (let i = 0; i < rs.length; i++) {
      const r = rs[i];
      if (r.type === "note") { out.push(`<tr class="sep note"><td colspan="3">${linkSpells(r.text, keys)}</td></tr>`); continue; }
      let n = 1;
      if (r.turn) while (rs[i + n]?.type === "act" && rs[i + n].turn === r.turn) n++;
      for (let k = 0; k < n; k++) {
        const x = rs[i + k];
        out.push(`<tr class="${k === 0 ? "sep" : "branch"}">${k === 0 ? `<td class="turn"${n > 1 ? ` rowspan="${n}"` : ""}>${esc(x.turn)}</td>` : ""}` +
          `<td class="cond${x.cond.length > 22 ? " long" : ""}">${linkSpells(x.cond, keys)}</td><td class="act">${linkSpells(x.act, keys)}</td></tr>`);
      }
      i += n - 1;
    }
    return `<table class="ptab"><thead><tr><th>${tr("ターン", "Turn")}</th><th>${tr("条件", "Condition")}</th><th>${tr("行動", "Action")}</th></tr></thead><tbody>${out.join("")}</tbody></table>`;
  };
  return secs.filter((x) => x.rows.length || x.head).map((x) =>
    `<div class="pattern">${x.head ? `<div class="phead">${linkSpells(x.head, keys)}</div>` : ""}${x.rows.length ? table(x.rows) : ""}</div>`).join("");
}
function pageBosses() {
  return h`<h1>${tr("ボス", "Bosses")}</h1>
  <div class="toolbar"><input id="f" placeholder="${tr("名前で絞り込み", "Filter by name")}"></div>
  <div class="grid boss-grid" id="list">${D.bosses.map((b) => h`<a class="card boss-card" href="#/enemy/${b.id}" data-q="${esc(L(b.name))}">
    <div class="boss-img">${imgTag(enemyImg(b.id))}</div>
    <div class="s">#${b.id}${b.lv ? ` / Lv${b.lv}` : ""}${b.stats ? ` / HP ${b.stats.HP.toLocaleString()}` : ""}</div>
    <div class="t">${esc(L(b.name))}</div>${weakList(b).length ? `<div class="boss-weak">${elChips(weakList(b))}</div>` : ""}</a>`).join("")}</div>`;
}

// ---- 画像 (docs/img が無い環境では非表示)
const charaImg = (id, s = "") => `img/chara/${String(id).padStart(3, "0")}${s}.webp`;
const enemyImg = (id) => `img/enemy/${String(id).padStart(5, "0")}.webp`;
const imgTag = (src, cls = "") => `<img class="${cls}" src="${src}" loading="lazy" alt="" onerror="this.remove()">`;
// バストアップ画像 (StandS) 内の顔の中心位置 (幅・高さに対する割合)。サムネイルで顔を中央に寄せるのに使う
const CHARA_FACE = {
  1:[.63,.55],2:[.62,.5],3:[.56,.43],4:[.56,.47],5:[.55,.47],6:[.5,.45],7:[.5,.52],8:[.51,.48],9:[.5,.45],10:[.6,.43],11:[.46,.45],12:[.48,.55],
  13:[.65,.55],14:[.64,.5],15:[.68,.5],16:[.51,.55],17:[.7,.47],18:[.56,.47],19:[.47,.55],20:[.57,.52],21:[.48,.58],22:[.69,.42],23:[.42,.53],24:[.69,.64],
  25:[.44,.5],26:[.57,.55],27:[.49,.57],28:[.67,.55],29:[.5,.45],30:[.65,.43],31:[.52,.48],32:[.56,.53],33:[.74,.46],34:[.53,.5],35:[.45,.53],36:[.53,.54],
  37:[.49,.57],38:[.66,.56],39:[.49,.57],40:[.59,.46],41:[.56,.46],42:[.55,.52],43:[.57,.43],44:[.49,.55],45:[.57,.4],46:[.52,.58],47:[.73,.49],48:[.56,.46],
};
// 枠 (overflow: hidden) 内で画像を THUMB_ZOOM 倍の幅に拡大し、点 (fx, fy) が中央に来るよう配置する (はみ出しはクランプ)
const THUMB_ZOOM = 1.5;
function centerFace(img, fx, fy) {
  const box = img.parentNode, iw = img.naturalWidth, ih = img.naturalHeight;
  if (!box.clientWidth || !box.clientHeight || !iw || !ih) return;
  const w = THUMB_ZOOM, h = (w * (box.clientWidth / box.clientHeight) * ih) / iw; // 枠の幅・高さを 1 とした画像サイズ
  const pos = (f, size) => Math.min(0, Math.max(1 - size, 0.5 - f * size)) * 100;
  Object.assign(img.style, { width: `${w * 100}%`, left: `${pos(fx, w).toFixed(1)}%`, top: `${pos(fy, h).toFixed(1)}%` });
}
const charaThumb = (id) => {
  const f = CHARA_FACE[id];
  const onload = f ? ` onload="centerFace(this,${f[0]},${f[1]})"` : "";
  return `<div class="thumb-s"><img src="${charaImg(id, "_s")}" loading="lazy" alt=""${onload} onerror="this.parentNode.remove()"></div>`;
};

// ---- 汎用ソート表
const tables = {};
function sortTable(id, cols, rows, opts = {}) {
  const st = tables[id] || (tables[id] = { key: opts.sort ?? 0, dir: opts.dir ?? 1 });
  st.cols = cols; st.rows = rows; st.opts = opts;
  return `<div class="table-wrap"><table class="list sortable" id="${id}"><thead><tr>${cols.map((c, i) =>
    `<th data-sort="${i}" class="${c.num ? "num" : ""}">${c.label}${st.key === i ? (st.dir > 0 ? " ▲" : " ▼") : ""}</th>`).join("")}</tr></thead>
    <tbody>${tableBody(id)}</tbody></table></div><p class="muted small" id="${id}-count"></p>`;
}
function tableBody(id) {
  const st = tables[id], c = st.cols[st.key];
  const q = (st.filter || "").toLowerCase();
  let rows = st.rows.filter((r) => (!q || (st.opts.text ? st.opts.text(r) : "").toLowerCase().includes(q)) && (!st.pred || st.pred(r)));
  rows = rows.slice().sort((a, b) => {
    const x = c.get(a), y = c.get(b);
    if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1;
    return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), "ja")) * st.dir;
  });
  st.count = rows.length;
  return rows.map((r) => `<tr${st.opts.rowAttr ? st.opts.rowAttr(r) : ""}>${st.cols.map((c) => `<td class="${c.num ? "num" : ""} ${c.cls || ""}">${c.fmt ? c.fmt(r) : esc(c.get(r) ?? "")}</td>`).join("")}</tr>`).join("");
}
function refreshTable(id) {
  const el = document.getElementById(id); if (!el) return;
  el.tBodies[0].innerHTML = tableBody(id);
  const st = tables[id];
  el.querySelectorAll("th").forEach((th, i) => (th.innerHTML = st.cols[i].label + (st.key === i ? (st.dir > 0 ? " ▲" : " ▼") : "")));
  const cnt = document.getElementById(id + "-count"); if (cnt) cnt.textContent = tr(`${st.count}件`, `${st.count} rows`);
}
const n0 = (v) => (v == null ? "" : Number(v).toLocaleString());
const itemName = (id) => { const it = D.items[id]; return it ? L(it.name) : `#${id}`; };
const itemLink = (id) => {
  const it = D.items[id];
  const href = it && it.kind === "サブ装備" ? `#/equip/${id}` : `#/drops?item=${id}`;
  return `<a href="${href}">${esc(itemName(id))}</a>${it && it.kind !== "サブ装備" ? ` <span class="chip kind">${term(it.kind)}</span>` : ""}`;
};

// ---- 敵一覧
function pageEnemies() {
  const S = ["HP", "攻撃", "魔力", "防御", "精神", "敏捷"];
  const cols = [
    { label: "ID", get: (e) => e.id, num: true },
    { label: tr("名前", "Name"), get: (e) => L(e.name), fmt: (e) => `<a href="#/enemy/${e.id}">${esc(L(e.name))}</a>${e.boss ? ' <span class="chip boss">BOSS</span>' : ""}` },
    { label: "Lv", get: (e) => e.lv, num: true },
    ...S.map((k) => ({ label: `${ico(k)}${term(k)}`, get: (e) => e.stats?.[k], num: true, fmt: (e) => n0(e.stats?.[k]) })),
    { label: "EXP", get: (e) => e.exp, num: true, fmt: (e) => n0(e.exp) },
    { label: "G", get: (e) => e.gold, num: true, fmt: (e) => n0(e.gold) },
    { label: tr("弱点", "Weak"), get: (e) => weakList(e).join(""), fmt: (e) => elChips(weakList(e)), cls: "nowrap" },
    { label: tr("種族", "Race"), get: (e) => raceText(e), cls: "small" },
  ];
  setTimeout(() => {
    const st = tables.enemies;
    const f = document.getElementById("ef"), k = document.getElementById("ek");
    const upd = () => { st.filter = f.value; st.pred = k.value === "boss" ? (e) => e.boss : k.value === "mob" ? (e) => !e.boss : null; refreshTable("enemies"); };
    f.oninput = upd; k.onchange = upd; upd();
  });
  return h`<h1>${tr("敵", "Enemies")}</h1>
  <div class="toolbar"><input id="ef" placeholder="${tr("名前・種族で絞り込み", "Filter by name / race")}"><select id="ek"><option value="">${tr("すべて", "All")}</option><option value="mob">${tr("雑魚", "Normal")}</option><option value="boss">${tr("ボス", "Boss")}</option></select></div>
  ${sortTable("enemies", cols, D.enemies, { text: (e) => L(e.name) + raceText(e) })}`;
}
const raceText = (e) => (e.race || []).map(term).join(tr("・", " / "));
const weakList = (e) => Object.entries(e.element || {}).filter(([, v]) => v < 100).map(([k]) => k);

function resTable(obj, label, weak = false) {
  if (!obj) return "";
  return `<table class="res"><tr><th>${label}</th>${Object.keys(obj).map((k) => `<th>${ico(k, "ico ico-l")}<span>${term(k)}</span></th>`).join("")}</tr>
    <tr><td></td>${Object.values(obj).map((v) => `<td class="${v < 100 && weak ? "weak" : v > 100 ? "resist" : ""}">${v}</td>`).join("")}</tr></table>`;
}
function pageEnemy(id) {
  const list = D.enemies, i = list.findIndex((b) => b.id === +id), b = list[i];
  if (!b) return `<p>${tr("見つかりません", "Not found")}</p>`;
  const prev = list[i - 1], next = list[i + 1];
  const keys = bossKeys(b);
  const spells = b.spellIds.map((sid) => D.spellById.get(sid)).filter(Boolean);
  return h`<div class="chara-head"><div><div class="sub">#${b.id}${b.boss ? " / BOSS" : ""}${b.race?.length ? " / " + raceText(b) : ""}</div><h1>${esc(L(b.name))}</h1></div>
    ${pageNav(prev, next, "enemy")}</div>
  <div class="enemy-top">${imgTag(enemyImg(b.id), "enemy-img")}<div class="enemy-info">
  <h3>${tr("ステータス", "Stats")}</h3>
  ${b.stats ? h`<table class="res stat" style="width:${(Object.keys(b.stats).length + 3) * 76}px"><tr><th>Lv</th>${Object.keys(b.stats).map((k) => `<th>${ico(k, "ico ico-l")}<span>${term(k)}</span></th>`).join("")}<th>EXP</th><th>G</th></tr>
    <tr><td>${b.lv}</td>${Object.values(b.stats).map((v) => `<td>${n0(v)}</td>`).join("")}<td>${n0(b.exp)}</td><td>${n0(b.gold)}</td></tr></table>
    ${b.rematch ? `<p class="muted small">${tr("再戦時の報酬", "Rematch reward")}: EXP ${n0(b.rematch.exp)} / ${n0(b.rematch.gold)}G</p>` : ""}
` : `<p class="muted">${tr("能力値は戦闘時に動的に決まる敵です。", "This enemy's stats are determined dynamically in battle.")}</p>`}
  ${b.element || b.ailment || b.debuff ? `<h3>${tr("耐性", "Resistances")}</h3>` : ""}${resTable(b.element, tr("属性", "Element"), true)}${resTable(b.ailment, tr("異常", "Ailment"))}${resTable(b.debuff, tr("低下", "Debuff"))}
  ${b.drops?.length ? h`<h3>${tr("ドロップ", "Drops")}</h3><table class="list"><tbody>${b.drops.map((d) => `<tr><td>${itemLink(d.item)}</td><td class="num">${(d.rate / 100).toFixed(d.rate % 100 ? 2 : 0)}%</td></tr>`).join("")}</tbody></table>` : ""}
  </div></div>
  ${L(b.desc) ? `<h2>${term("主要行動パターン")}</h2>${patternView(L(b.desc), keys)}` : ""}
  <h2>${tr("使用スペル", "Spells Used")} (${spells.length}${b.autoAttack ? tr(" + 通常攻撃", " + Attack") : ""})</h2>
  <div class="spells">${spells.map((s) => spellCard(s)).join("")}</div>`;
}
const pageBoss = pageEnemy;

// ---- 装備
// 素材: {item, n}。item は 1〜499 サブ装備 / 500+N 素材
const matText = (m) => `${itemLink(m.item)} <span class="muted">×${m.n}</span>`;
const matList = (ms, sep = "<br>") => (ms || []).map(matText).join(sep);
const usedIn = (id) => D.equips.sub.filter((q) => q.materials.some((m) => m.item === id));
const bonusText = (q, sep) => (q.bonuses || []).map((b) => `<span class="chip lv">${tr("強化", "+")}Lv${b.lv}</span> ${esc(L(b.name))} <span class="muted">+${b.value}</span>`).join(sep);
function pageEquips() {
  const ST = ["HP", "MP", "TP", "攻撃", "防御", "魔力", "精神", "敏捷", "命中", "回避"];
  const resSum = (q, keys) => Object.entries(q.stats).filter(([k]) => k.endsWith("耐性") && keys.includes(k.replace("耐性", ""))).map(([k, v]) => `${k.replace("耐性", "")}${v}`).join(" ");
  const cols = [
    { label: tr("名前", "Name"), cls: "name-cell", get: (q) => L(q.name), fmt: (q) => `<a href="#/equip/${q.id}">${esc(L(q.name))}</a>${q.rarity ? ` <span class="chip rare">${term(q.rarity)}</span>` : ""}` },
    { label: "R", get: (q) => q.rank, num: true },
    ...ST.map((k) => ({ key: k, label: `${ico(k)}${term(k)}`, get: (q) => q.stats[k], num: true })),
    { label: tr("属性耐性", "Element Res."), get: (q) => resSum(q, ELEMS), fmt: (q) => resChips(q.stats, ELEMS), cls: "res-cell" },
    { label: tr("異常・低下耐性", "Ailment / Debuff Res."), get: (q) => resSum(q, AILS), fmt: (q) => resChips(q.stats, AILS), cls: "res-cell" },
    { label: term("特殊効果"), get: (q) => (q.bonuses || []).map((b) => L(b.name)).join(" "), fmt: (q) => bonusText(q, "<br>"), cls: "small nowrap" },
    { label: tr("必要素材", "Materials"), get: (q) => q.materials.map((m) => itemName(m.item)).join(" "), fmt: (q) => matList(q.materials), cls: "small nowrap" },
    { label: tr("強化率", "Upgrade %"), get: (q) => q.growth, num: true },
    { label: tr("価格", "Price"), get: (q) => q.price, num: true, fmt: (q) => n0(q.price) },
    { label: tr("カテゴリ", "Category"), get: (q) => catText(q), cls: "small" },
  ];
  const cats = D.meta.categories, stats = D.meta.equipStats;
  setTimeout(() => {
    const st = tables.equips;
    const f = document.getElementById("qf"), c = document.getElementById("qc"), s = document.getElementById("qs"), r = document.getElementById("qr");
    const upd = () => {
      st.filter = f.value;
      st.pred = (q) => (!c.value || q.cats.includes(c.value)) && (!s.value || q.stats[s.value]) && (!r.value || String(q.rank) === r.value || q.rarity === r.value);
      if (s.value) { const i = st.cols.findIndex((x) => x.key === s.value); if (i >= 0) { st.key = i; st.dir = -1; } }
      refreshTable("equips");
    };
    f.oninput = c.onchange = s.onchange = r.onchange = upd; upd();
  });
  const opt = (x) => `<option value="${x}">${term(x)}</option>`, all = tr("すべて", "All");
  return h`<h1>${term("サブ装備")}</h1>
  <div class="toolbar"><input id="qf" placeholder="${tr("名前・効果で絞り込み", "Filter by name / effect")}">
    <select id="qc"><option value="">${tr("カテゴリ", "Category")}: ${all}</option>${cats.map(opt).join("")}</select>
    <select id="qs"><option value="">${tr("能力", "Stat")}: ${all}</option>${stats.map(opt).join("")}</select>
    <select id="qr"><option value="">${tr("ランク", "Rank")}: ${all}</option><option value="1">R1</option><option value="2">R2</option><option value="3">R3</option>${opt("ユニーク")}${opt("レジェンダリー")}</select></div>
  ${sortTable("equips", cols, D.equips.sub, { text: (q) => L(q.name) + q.materials.map((m) => itemName(m.item)).join("") + (q.bonuses || []).map((b) => L(b.name)).join("") + catText(q) })}
  <h2>${tr("メイン装備（キャラ別）", "Main Equipment (by Character)")}</h2>
  ${sortTable("mains", [
    { label: tr("キャラ", "Character"), get: (m) => m.char, fmt: (m) => `<a href="#/char/${m.char}">${esc(L(D.characters.find((c) => c.id === m.char)?.name))}</a>` },
    { label: "Rank", get: (m) => m.rank, num: true },
    { label: tr("名前", "Name"), get: (m) => L(m.name) },
    { label: tr("ランクアップ素材", "Rank-Up Materials"), get: (m) => m.materials.map((x) => itemName(x.item)).join(" "), fmt: (m) => matList(m.materials), cls: "small" },
  ], D.equips.main, { sort: 0 })}`;
}
const catText = (q) => q.cats.map(term).join(tr("・", " / "));
function dropSources(itemId) {
  const out = [];
  for (const e of D.enemies) for (const d of e.drops || []) if (d.item === itemId) out.push({ e, rate: d.rate });
  return out.sort((a, b) => b.rate - a.rate);
}
function pageEquip(id) {
  const q = D.equips.sub.find((x) => x.id === +id);
  if (!q) return `<p>${tr("見つかりません", "Not found")}</p>`;
  const src = dropSources(q.id);
  return h`<div class="sub">${term("サブ装備")} #${q.id} / ${tr("ランク", "Rank ")}${q.rank}${q.rarity ? " / " + term(q.rarity) : ""} / ${catText(q)}</div><h1>${esc(L(q.name))}</h1>
  <div class="spell"><dl class="kv">${Object.entries(q.stats).map(([k, v]) => `<dt>${ico(k.replace("耐性", ""))}${term(k)}</dt><dd>+${v}</dd>`).join("")}
    <dt>${term("特殊効果")}</dt><dd>${bonusText(q, "<br>") || "—"}</dd>
    <dt>${tr("強化上昇率", "Upgrade Rate")}</dt><dd>${q.growth}%${tr("（推定）", " (est.)")}</dd><dt>${tr("価格", "Price")}</dt><dd>${n0(q.price)}</dd>
    <dt>${tr("必要素材", "Materials")}</dt><dd>${matList(q.materials) || "—"}</dd>
    ${q.enhance ? `<dt>${tr("強化素材", "Upgrade Material")}</dt><dd>${itemLink(q.enhance)} <span class="muted">${tr("（強化Lv2 / 5 / 9 からの強化で ×1 / ×2 / ×3）", "(×1 / ×2 / ×3 when upgrading from Lv2 / 5 / 9)")}</span></dd>` : ""}</dl>
    ${L(q.desc) ? `<div class="desc">${esc(L(q.desc))}</div>` : ""}</div>
  ${(() => { const u = usedIn(q.id); return u.length ? `<h2>${tr("この装備を素材にする装備", "Used as Material for")} (${u.length})</h2><p>${u.map((x) => `<a href="#/equip/${x.id}">${esc(L(x.name))}</a>`).join(" / ")}</p>` : ""; })()}
  <h2>${tr("ドロップする敵", "Dropped by")} (${src.length})</h2>
  ${src.length ? `<table class="list"><tbody>${src.map(({ e, rate }) => `<tr><td><a href="#/enemy/${e.id}">${esc(L(e.name))}</a>${e.boss ? ' <span class="chip boss">BOSS</span>' : ""}</td><td class="num">${(rate / 100).toFixed(2)}%</td></tr>`).join("")}</tbody></table>` : `<p class="muted">${tr("敵からのドロップなし（ショップ・宝箱など）", "Not dropped by enemies (shops, chests, etc.)")}</p>`}`;
}

// ---- ドロップ表
function pageDrops(_, params) {
  const rows = [];
  for (const e of D.enemies) for (const d of e.drops || []) rows.push({ e, item: d.item, rate: d.rate, kind: D.items[d.item]?.kind || "?" });
  const kinds = [...new Set(rows.map((r) => r.kind))];
  const cols = [
    { label: tr("アイテム", "Item"), get: (r) => itemName(r.item), fmt: (r) => itemLink(r.item) },
    { label: tr("種別", "Type"), get: (r) => term(r.kind) },
    { label: tr("敵", "Enemy"), get: (r) => L(r.e.name), fmt: (r) => `<a href="#/enemy/${r.e.id}">${esc(L(r.e.name))}</a>${r.e.boss ? ' <span class="chip boss">BOSS</span>' : ""}` },
    { label: tr("敵Lv", "Lv"), get: (r) => r.e.lv, num: true },
    { label: tr("確率", "Rate"), get: (r) => r.rate, num: true, fmt: (r) => (r.rate / 100).toFixed(2) + "%" },
  ];
  const pre = params.get("item");
  setTimeout(() => {
    const st = tables.drops;
    const f = document.getElementById("df"), k = document.getElementById("dk");
    if (pre) f.value = itemName(+pre);
    const upd = () => { st.filter = f.value; st.pred = k.value ? (r) => r.kind === k.value : null; refreshTable("drops"); };
    f.oninput = k.onchange = upd; upd();
  });
  return h`<h1>${tr("ドロップテーブル", "Drop Table")}</h1>
  <div class="toolbar"><input id="df" placeholder="${tr("アイテム名・敵名で絞り込み", "Filter by item / enemy")}"><select id="dk"><option value="">${tr("種別", "Type")}: ${tr("すべて", "All")}</option>${kinds.map((x) => `<option value="${x}">${term(x)}</option>`).join("")}</select></div>
  ${sortTable("drops", cols, rows, { sort: 4, dir: -1, text: (r) => itemName(r.item) + L(r.e.name) })}`;
}

// ---- 習得スペル / 鍛練 / バフ
function pageLearn() {
  return h`<h1>${tr("習得スペル", "Learnable Spells")}</h1>
  <div class="spells">${D.learnables.map((s) => spellCard(s)).join("")}</div>`;
}
function pageTraining() {
  const t = D.training, by = new Map(t.skills.map((s) => [s.id, s]));
  const tree = t.tree.map((n) => n);
  const chains = new Map();
  for (const n of t.tree) {
    const base = by.get(n.id); if (!base) continue;
    const chain = [base];
    for (let k = n.id + 1; by.has(k) && baseOf(by.get(k).name.ja) === baseOf(base.name.ja) && /[+＋]$/.test(by.get(k).name.ja); k++) chain.push(by.get(k));
    chains.set(n.id, chain);
  }
  return h`<h1>${tr("鍛練スキルツリー", "Training Skill Tree")}</h1>
  ${treeView(tree, (x) => by.get(x), { training: true })}
  <h2>${tr("スキル一覧", "Skills")}</h2>
  <table class="list"><thead><tr>${skillHead()}</tr></thead><tbody>
  ${[...chains.values()].map((ch) => ch.map((k, j) => h`<tr id="sk-${k.id}"${j === 0 ? ' class="group-first"' : ""}><td class="nowrap">${esc(L(k.name))}</td>
    <td>${k.cost}</td><td class="desc-cell">${decorate(L(k.desc))}</td></tr>`).join("")).join("")}
  </tbody></table>`;
}
function pageBuffs() {
  return h`<h1>${tr("バフ・状態異常", "Buffs & Ailments")}</h1>
  <div class="toolbar"><input id="f" placeholder="${tr("名前・説明で絞り込み", "Filter by name / description")}"></div>
  <table class="list" id="list"><thead><tr><th>${tr("名前", "Name")}</th><th>${tr("説明", "Description")}</th></tr></thead><tbody>
  ${D.buffs.map((b) => h`<tr id="bf-${b.id}" data-q="${esc(L(b.name) + L(b.desc))}"><td class="nowrap">${esc(L(b.name))}</td><td class="desc-cell">${esc(L(b.desc))}</td></tr>`).join("")}
  </tbody></table>`;
}
function pageAbout() {
  return lang === "en" ? ABOUT_EN : h`<h1>凡例・注意事項</h1>
  <div class="note-box">テキストデータ (Content/txt1/*.tsv, data1/SkillTree/*.csv) と、実行ファイル内の敵クラス定義から自動抽出した非公式データです。
  スペル処理内で動的に計算される値 (結界・回復量など) は含まれていません。</div>
  <h2>敵データ</h2>
  <dl class="kv">
    <dt>能力値</dt><dd>各敵クラスのコンストラクタが設定する基本値 (Lv, HP, 攻撃, 魔力, 防御, 精神, 敏捷, 命中, 回避, EXP, お金)。レア敵は HP+1/3・能力+20%・EXP/お金1.5倍の補正が別途かかる。</dd>
    <dt>耐性</dt><dd>100 が標準。属性9種 / 状態異常7種 / 能力低下7種（低下耐性の並びは 攻撃・防御・魔力・精神・敏捷・命中・回避 と推定）。</dd>
    <dt>ドロップ</dt><dd>(アイテム, 確率/10000) × 最大6枠。アイテムIDは 1〜499 サブ装備 / 500+N 素材 / 800+N 特殊アイテム / 1000+N 覚醒アイテム。ボス (ID 7000番台) は難易度ハードで EXP・お金・ドロップ率2倍、ルナティックで3倍。</dd>
    <dt>使用スペル</dt><dd>各敵の行動決定関数が呼ぶスペルIDを列挙したもの（確率や条件は行動パターン文を参照）。</dd>
  </dl>
  <h2>装備</h2>
  <dl class="kv">
    <dt>能力値</dt><dd>SubEquip.tsv の28列。最後の2列「低下耐性」「MP回復」は推定。</dd>
    <dt>必要素材</dt><dd>SubEquip.tsv の4列 (メイン装備は MainEquip.tsv の5列)。コード = アイテムID×100 + 個数（実行ファイルの表示処理「%s × %d」で確認）。アイテムID 1〜499 はサブ装備なので、他のサブ装備を素材にするものがある。</dd>
    <dt>強化素材</dt><dd>月光石系のアイテムID。強化Lv 2 / 5 / 9 の時点からの強化で ×1 / ×2 / ×3 消費。</dd>
    <dt>強化率</dt><dd>強化による基本効果上昇率と推定。</dd>
    <dt>特殊効果</dt><dd>SubEquip.tsv の3列。コード = SpecialEffect.csv の行番号×1000 + 効果量で、装備の強化Lvが 3 / 6 / 9 に達すると順に加算される（実行ファイルの処理で確認）。</dd>
  </dl>
  <h2>スペル数値の読み方</h2>
  <dl class="kv">
    <dt>威力(能力依存)</dt><dd>Spell.tsv「威力(16桁)」を3桁ずつ分解。並びは 攻撃 / 魔力 / 防御 / 精神 / 敏捷（後ろ3つは推定）。先頭が 22 のものは回復系として「回復依存」と表示。</dd>
    <dt>敵側防御効果</dt><dd>「防御(7桁)」を 防御 / 精神 に分解したもの。</dd>
    <dt>ダメ倍率</dt><dd>「ダメ倍率」列の値。スキルの「威力がNポイント上昇」はこの値または能力依存値への加算と思われます。</dd>
    <dt>基本効果</dt><dd>実行ファイル内の各スペルクラスが持つ「付与バフ表」(バフID × 効果量・補助値・付与率) を、ゲーム内スペル詳細と同じ書式で表示したもの。状態異常は「効果量 / 付与率」、能力上昇は効果量%、能力低下は「効果量% / 付与率」。条件付きの変化は、スペルクラス内の分岐 (スキル習得判定・敵/味方の判定) ごとに表示。スキル条件はそのキャラのスキルツリーで習得できるもので、通常プレイで発動する。「敵が使用した場合」はボスが同じスペルを使うときの効果。スペル処理内で動的に計算される効果 (結界・回復量など) は含まれない。</dd>
    <dt>命中補正</dt><dd>10000 以上は必中。</dd>
    <dt>範囲</dt><dd>百の位=陣営 (敵/味方/自分/敵味方)、十の位=形状 (単体/一列/周囲/全体)。一の位の修飾は 1=拡散・2=減衰 と推定（※印）。</dd>
    <dt>属性</dt><dd>1炎 2氷 3風 4然 5魔 6霊 7冥 8物 9無。複数桁は複合属性。</dd>
    <dt>制限</dt><dd>スペルCT・発動T倍数・発動T以上・ターンコストをゲーム内表記 (Battle.tsv) に合わせて表示。</dd>
  </dl>
  <h2>スキルツリー</h2>
  <p>各セル「ID/前提」の前提は3桁 (行[1始まり] + 列2桁) の連結として解釈し、線で表示しています。前提が複数ある場合の AND/OR は未検証です。</p>
  <h2>ボスのスペル対応</h2>
  <p>行動パターン文中の技名と Spell.tsv の名前を照合して自動で紐付けています。誤対応の可能性があります。</p>`;
}
const ABOUT_EN = `<h1>Notes &amp; Legend</h1>
  <div class="note-box">Unofficial data extracted automatically from the game's text tables (Content/txt1/*.tsv, data1/SkillTree/*.csv) and the enemy class definitions in the executable.
  Values computed dynamically inside spell logic (barriers, healing amounts, etc.) are not included.</div>
  <h2>Enemy Data</h2>
  <dl class="kv">
    <dt>Stats</dt><dd>Base values set by each enemy class's constructor (Lv, HP, ATK, MAG, DEF, MND, SPD, ACC, EVA, EXP, money). Rare enemies additionally get HP +1/3, stats +20% and EXP/money ×1.5.</dd>
    <dt>Resistances</dt><dd>100 is normal. 9 elements / 7 ailments / 7 debuffs (debuff order assumed to be ATK, DEF, MAG, MND, SPD, ACC, EVA).</dd>
    <dt>Drops</dt><dd>(item, rate/10000) × up to 6 slots. Item IDs: 1–499 sub equipment / 500+N materials / 800+N special items / 1000+N awakening items. Bosses (IDs in the 7000s) give double EXP, money and drop rates on Hard and triple on Lunatic.</dd>
    <dt>Spells Used</dt><dd>Spell IDs called by each enemy's action selection function (see the boss pattern text for odds and conditions).</dd>
  </dl>
  <h2>Equipment</h2>
  <dl class="kv">
    <dt>Stats</dt><dd>28 columns of SubEquip.tsv. The last two ("DBF Res." and "MP Regen") are assumptions.</dd>
    <dt>Materials</dt><dd>4 columns of SubEquip.tsv (5 columns of MainEquip.tsv for main equipment). Code = item ID × 100 + count (confirmed by the "%s × %d" display code in the executable). Item IDs 1–499 are sub equipment, so some items use other sub equipment as material.</dd>
    <dt>Upgrade Material</dt><dd>Item ID of the moonlight stone family. Upgrading from Lv 2 / 5 / 9 consumes ×1 / ×2 / ×3.</dd>
    <dt>Upgrade %</dt><dd>Assumed to be the basic effect increase per upgrade.</dd>
    <dt>Special Effects</dt><dd>3 columns of SubEquip.tsv. Code = row number in SpecialEffect.csv × 1000 + amount; added in order as the equipment reaches upgrade Lv 3 / 6 / 9 (confirmed in the executable).</dd>
  </dl>
  <h2>Reading Spell Numbers</h2>
  <dl class="kv">
    <dt>Attack POW</dt><dd>Spell.tsv "power (16 digits)" split into groups of 3 digits, in the order ATK / MAG / DEF / MND / SPD (the last three are assumed). Entries starting with 22 are healing and shown as "Restoration POW".</dd>
    <dt>Guard Factor</dt><dd>"Defense (7 digits)" split into DEF / MND.</dd>
    <dt>Damage Multiplier</dt><dd>Value of the damage multiplier column. Skills that "increase POW by N points" probably add to this value or to the stat-based value.</dd>
    <dt>Basic Effects</dt><dd>The buff table each spell class holds in the executable (buff ID × amount, secondary value, chance), shown in the same format as the in-game spell details. Ailments show "amount / chance", stat buffs show amount %, stat debuffs show "amount % / chance". Conditional changes are shown per branch in the spell class (skill learned / enemy or ally caster). Skill conditions are skills from that character's tree and trigger in normal play. "When used by an enemy" is the effect when a boss uses the same spell. Effects computed dynamically (barriers, healing amounts, etc.) are not included.</dd>
    <dt>ACC Modifier</dt><dd>10000 or more means it cannot miss.</dd>
    <dt>Target</dt><dd>Hundreds digit = side (enemy / ally / self / both), tens digit = shape (single / row / area / all). The ones digit is assumed to mean 1 = spread, 2 = diminished (marked ※).</dd>
    <dt>Element</dt><dd>1 FIR, 2 CLD, 3 WND, 4 NTR, 5 MYS, 6 SPI, 7 DRK, 8 PHY, 9 NON. Multiple digits mean a combined element.</dd>
    <dt>Restrictions</dt><dd>Cooldown, turn multiple, minimum turn and turn cost, worded as in the game (Battle.tsv).</dd>
  </dl>
  <h2>Skill Trees</h2>
  <p>The prerequisite in each "ID/prerequisite" cell is read as concatenated 3-digit codes (row [1-based] + 2-digit column) and drawn as lines. Whether multiple prerequisites are AND or OR has not been verified.</p>
  <h2>Boss Spell Links</h2>
  <p>Move names in the boss pattern text are matched against names in Spell.tsv automatically. Some links may be wrong.</p>`;

// ---- パッチノート (ReadMe の更新履歴。名前は tools/patches.py でデータと照合済み)
const PATCH_TAG = { 追加: "add", Addition: "add", バグ: "bug", Bugfix: "bug", QoL: "qol", システム: "sys", System: "sys", 仕様変更: "sys",
  Functionality: "sys", バランス調整: "bal", バランス: "bal", Balance: "bal", ボス調整: "bal", "Boss Balance": "bal" };
function patchLink(g) {
  const enc = encodeURIComponent;
  const href = { sp: `#/char/${g.c}?sp-${g.id}`, sk: `#/char/${g.c}?sk-${g.id}`, ls: `#/learn?sp-${g.id}`, tr: `#/training?sk-${g.id}`,
    ca: `#/?sp-${g.id}`, eq: `#/equip/${g.id}`, it: `#/drops?item=${g.id}`, en: `#/enemy/${g.id}`, es: `#/enemy/${g.e}?sp-${g.id}`,
    bf: `#/buffs?bf-${g.id}`, "?": `#/search/${enc(canon(g.s))}` }[g.k];
  const tip = { sp: "s:", ls: "s:", ca: "s:", es: "s:", sk: "k:", tr: "k:" }[g.k];
  const dt = g.k === "bf" ? ` data-tip="b:${esc(g.s.slice(1, -1))}"` : tip ? ` data-tip="${tip}${g.id}"` : "";
  return `<a class="pl pl-${g.k}" href="${href}"${dt}${g.k === "?" ? ' title="${tr("同名が複数あるため検索結果へ", "Multiple matches: opens search")}"' : ""}>${esc(g.s)}</a>`;
}
const patchHtml = (segs) => segs.map((g) => (typeof g === "string" ? decorate(g) : patchLink(g))).join("");
const patchPlain = (segs) => segs.map((g) => (typeof g === "string" ? g : g.s)).join("");
function patchItem(b) {
  // 日本語の「対象　　説明」形式は対象部分を見出しとして分ける
  let head = [], body = b.text;
  const i = b.text.findIndex((g) => typeof g === "string" && /[\u3000 ]{2,}/.test(g));
  if (i >= 0 && patchPlain(b.text.slice(0, i)).length + b.text[i].search(/[\u3000 ]{2,}/) > 0) {
    const g = b.text[i], m = /[\u3000 ]{2,}/.exec(g);
    head = [...b.text.slice(0, i), g.slice(0, m.index)];
    body = [g.slice(m.index + m[0].length), ...b.text.slice(i + 1)];
  }
  const q = [b.tag, patchPlain(b.text), ...b.notes.map(patchPlain)].join(" ");
  return h`<li class="pi" data-q="${esc(q)}"><span class="ptag t-${PATCH_TAG[b.tag] || "etc"}">${esc(b.tag)}</span>
    <div class="pbody">${head.length ? `<span class="psub">${patchHtml(head)}</span>` : ""}${patchHtml(body)}
    ${b.notes.map((n) => `<div class="pnote">${patchHtml(n)}</div>`).join("")}</div></li>`;
}
function pagePatches() {
  const P = D.patches, vid = (p) => `v-${p.demo ? "demo" : ""}${p.ver}`;
  const label = (p) => `${p.demo ? (lang === "en" ? "Demo " : "体験版 ") : ""}ver${p.ver}`;
  return h`<h1>${tr("パッチノート", "Patch Notes")}</h1>
  <p class="sub">${tr("ゲーム同梱の ReadMe (更新履歴) から抽出。スペル・スキル・装備・アイテム・敵・バフ名は各ページへリンクしています（自動照合のため誤対応の可能性あり）。",
    "Taken from the update history in the game's ReadMe. Spell, skill, equipment, item, enemy and buff names link to their pages (matched automatically, so some links may be wrong).")}</p>
  <div class="toolbar"><input id="f" placeholder="${tr("本文で絞り込み (例: バグ, マスタースパーク)", "Filter (e.g. Bugfix, Master Spark)")}"></div>
  <div class="ptoc">${P.map((p) => `<a href="#" data-jump="${vid(p)}">${esc(label(p))}</a>`).join("")}</div>
  <div id="list">${P.map((p) => {
    const blocks = p[lang]?.length ? p[lang] : p.ja.length ? p.ja : p.en;
    const fb = !p[lang]?.length && blocks.length ? `<p class="muted small">${lang === "en" ? "(No English notes for this version)" : "(この版の日本語の記載なし)"}</p>` : "";
    const out = [];
    let ul = [];
    const flush = () => { if (ul.length) out.push(`<ul class="plist">${ul.join("")}</ul>`); ul = []; };
    for (const b of blocks) {
      if (b.t === "item") { ul.push(patchItem(b)); continue; }
      flush();
      out.push(`<div class="${b.foot ? "pfoot" : "ppara"}" data-q="${esc(b.lines.map(patchPlain).join(" "))}">${b.lines.map(patchHtml).join("<br>")}</div>`);
    }
    flush();
    return h`<section class="patch" id="${vid(p)}"><h2>${esc(label(p))} <span class="pdate">${p.date}</span></h2>${fb}${out.join("")}</section>`;
  }).join("")}</div>`;
}

function pageSearch(q) {
  q = decodeURIComponent(q || "").trim().toLowerCase();
  if (!q) return `<p>${tr("検索語を入力してください", "Enter a search term")}</p>`;
  const hit = (o) => [o.ja, o.en].some((v) => (v || "").toLowerCase().includes(q));
  const out = [];
  for (const c of D.characters) {
    for (const s of c.spells) if (!s.shared && (hit(s.name) || hit(s.desc))) out.push([tr("スペル", "Spell"), `#/char/${c.id}`, L(s.name), L(c.name), `sp-${s.id}`]);
    for (const k of c.skills) if (!k.shared && (hit(k.name) || hit(k.desc))) out.push([tr("スキル", "Skill"), `#/char/${c.id}`, L(k.name), L(c.name), `sk-${k.id}`]);
  }
  for (const b of D.enemies) if (hit(b.name) || hit(b.desc)) out.push([b.boss ? tr("ボス", "Boss") : tr("敵", "Enemy"), `#/enemy/${b.id}`, L(b.name), b.lv ? "Lv" + b.lv : "", ""]);
  for (const q of D.equips.sub) if (hit(q.name) || hit(q.desc)) out.push([tr("装備", "Equip"), `#/equip/${q.id}`, L(q.name), q.rarity ? term(q.rarity) : "", ""]);
  for (const [id, it] of Object.entries(D.items)) if (it.kind !== "サブ装備" && hit(it.name)) out.push([term(it.kind), `#/drops?item=${id}`, L(it.name), "", ""]);
  for (const s of D.learnables) if (hit(s.name) || hit(s.desc)) out.push([tr("習得スペル", "Learnable"), "#/learn", L(s.name), "", `sp-${s.id}`]);
  for (const b of D.buffs) if (hit(b.name)) out.push([tr("バフ", "Buff"), "#/buffs", L(b.name), L(b.desc).slice(0, 60), ""]);
  return h`<h1>${tr("検索", "Search")}: ${esc(q)}</h1><p class="sub">${tr(`${out.length}件`, `${out.length} results`)}</p>
  <table class="list"><tbody>${out.slice(0, 500).map(([t, href, n, sub, anchor]) =>
    `<tr><td class="nowrap"><span class="chip">${t}</span></td><td><a href="${href}${anchor ? "?" + anchor : ""}">${esc(n)}</a></td><td class="muted">${esc(sub)}</td></tr>`).join("")}</tbody></table>`;
}

// ------------------------------------------------------------ router
function route() {
  const raw = location.hash.slice(1) || "/";
  const [path, anchor] = raw.split("?");
  const seg = path.split("/").filter(Boolean);
  const pages = { "": pageHome, chars: pageChars, char: pageChar, bosses: pageBosses, boss: pageBoss, learn: pageLearn,
    enemies: pageEnemies, enemy: pageEnemy, equips: pageEquips, equip: pageEquip, drops: pageDrops,
    training: pageTraining, buffs: pageBuffs, patches: pagePatches, about: pageAbout, search: pageSearch };
  const fn = pages[seg[0] || ""] || pageHome;
  const params = new URLSearchParams(anchor && anchor.includes("=") ? anchor : "");
  hideTip(); tipReg.clear(); applyStatic();
  app.innerHTML = fn(seg[1], params);
  document.querySelectorAll("[data-nav]").forEach((a) => a.classList.toggle("active", !!seg[0] && (a.dataset.nav === seg[0] || a.dataset.nav === seg[0] + "s" || a.dataset.nav === seg[0] + "es")));
  bindFilter();
  if (anchor && !anchor.includes("=")) jump(anchor); else window.scrollTo(0, 0);
}
// index.html の固定文言: data-en (中身) / data-en-ph (placeholder) を言語に合わせて差し替え
function applyStatic() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-en]").forEach((el) => { el.dataset.ja ??= el.innerHTML; el.innerHTML = tr(el.dataset.ja, el.dataset.en); });
  document.querySelectorAll("[data-en-ph]").forEach((el) => { el.dataset.jaPh ??= el.placeholder; el.placeholder = tr(el.dataset.jaPh, el.dataset.enPh); });
  document.title = tr("東方の迷宮tri データベース", "Labyrinth of Touhou Tri Database");
}
function jump(id) {
  const el = document.getElementById(id);
  if (!el) return;
  el.scrollIntoView({ behavior: "smooth", block: "center" });
  el.classList.add("flash"); setTimeout(() => el.classList.remove("flash"), 1600);
  if (el.tagName === "TR") { el.style.background = "#e0607e33"; setTimeout(() => (el.style.background = ""), 1600); }
}
function bindFilter() {
  const f = document.getElementById("f"), list = document.getElementById("list");
  if (!f || !list) return;
  f.addEventListener("input", () => {
    const q = f.value.trim().toLowerCase();
    list.querySelectorAll("[data-q]").forEach((e) => (e.style.display = !q || e.dataset.q.toLowerCase().includes(q) ? "" : "none"));
  });
}

// ------------------------------------------------------------ events
app.addEventListener("click", (e) => {
  const th = e.target.closest("th[data-sort]");
  if (th) {
    const id = th.closest("table").id, st = tables[id], k = +th.dataset.sort;
    st.dir = st.key === k ? -st.dir : (st.cols[k].num ? -1 : 1); st.key = k; refreshTable(id); return;
  }
  const j = e.target.closest("[data-jump]");
  if (j) { e.preventDefault(); jump(j.dataset.jump); return; }
  const sk = e.target.closest(".sk");
  if (sk) jump("sp-" + sk.dataset.sid);
});
app.addEventListener("mouseover", (e) => {
  const t = e.target.closest("[data-tip]");
  if (t && !t.contains(e.relatedTarget)) showTip(t);
  const node = e.target.closest(".node");
  if (node) highlight(node.dataset.id, true);
});
app.addEventListener("mouseout", (e) => {
  const t = e.target.closest("[data-tip]");
  if (t && !t.contains(e.relatedTarget)) hideTip();
  const node = e.target.closest(".node");
  if (node) highlight(node.dataset.id, false);
});
function highlight(id, on) {
  const node = document.querySelector(`.node[data-id="${id}"]`);
  if (node?.dataset.fam) node.parentNode.querySelectorAll(".node[data-fam]").forEach((x) => {
    if (x.dataset.fam !== node.dataset.fam) return;
    x.classList.toggle("fam-root", on && x.dataset.role === "root");
    x.classList.toggle("fam-up", on && x.dataset.role === "up");
  });
  document.querySelectorAll(`line[data-a="${id}"],line[data-b="${id}"]`).forEach((l) => {
    l.classList.toggle("hl", on);
    const other = l.dataset.a === id ? l.dataset.b : l.dataset.a;
    document.querySelector(`.node[data-id="${other}"]`)?.classList.toggle("hl", on);
  });
}
document.getElementById("search-form").addEventListener("submit", (e) => {
  e.preventDefault();
  location.hash = "#/search/" + encodeURIComponent(document.getElementById("search").value);
});
document.getElementById("lang").addEventListener("click", () => {
  lang = lang === "ja" ? "en" : "ja";
  localStorage.setItem("lang", lang);
  route();
});
window.addEventListener("hashchange", route);
// 固定ヘッダの高さを CSS 変数へ (折り返しで高さが変わるため)
const hdr = document.querySelector(".site-header");
new ResizeObserver(() => document.documentElement.style.setProperty("--hh", hdr.offsetHeight + "px")).observe(hdr);
window.addEventListener("scroll", hideTip, { passive: true });

// ------------------------------------------------------------ boot
applyStatic();
Promise.all(FILES.map((f) => fetch(`data/${f}.json`, { cache: "no-cache" }).then((r) => r.json()))).then((res) => {
  FILES.forEach((f, i) => (D[f] = res[i]));
  D.bosses = D.enemies.filter((e) => e.boss);
  D.spellById = new Map(D.commonActions.map((s) => [s.id, s]));
  for (const s of D.enemySpells) D.spellById.set(s.id, s);
  for (const c of D.characters) for (const s of c.spells) D.spellById.set(s.id, s);
  for (const s of D.learnables) D.spellById.set(s.id, s);
  D.skillById = new Map(D.characters.flatMap((c) => c.skills.map((k) => [k.id, k])));
  for (const k of D.training.skills) D.skillById.set(k.id, k);
  D.src = buildSources();
  for (const b of D.buffs) { buffIndex.set(b.name.ja, b); buffIndex.set(b.name.en, b); }
  route();
}).catch((err) => {
  app.innerHTML = `<p>${tr("データの読み込みに失敗しました。ローカルで開く場合は HTTP サーバー経由で開いてください", "Failed to load data. When opening locally, serve it over HTTP")} (${tr("例", "e.g.")} <code>python -m http.server -d docs</code>)</p><pre>${esc(err)}</pre>`;
});
