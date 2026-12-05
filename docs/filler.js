// 応募フォーム自動入力スクリプト（ページ内で実行）
// - 空欄の入力欄だけを埋める。送信ボタン・CAPTCHA・規約同意チェックには触らない。
// - 入力した欄は黄色、未入力の必須欄は赤でハイライトする。
(values) => {
  const RULES = [
    // [キー, 正規表現]  上から順に判定（より具体的なものを先に）
    ['email_confirm', /(確認|再入力|もう一度|confirm|again|re[-_]?enter).*(mail|メール)|(mail|メール).*(確認|再入力|confirm|again|2$)/i],
    ['email', /e-?mail|メール|mail_?addr/i],
    ['zip', /郵便|〒|zip|postal|post_?code|yubin/i],
    ['prefecture', /都道府県|pref|state|region/i],
    ['address2', /建物|マンション|ビル|部屋|address_?2|addr_?2|building|apartment/i],
    ['city', /市区町村|市区郡|city|town|locality/i],
    ['address1', /番地|丁目|町名|address_?1|addr_?1|street/i],
    ['address', /住所|所在地|address|addr/i],
    ['tel', /電話|携帯|tel|phone|mobile|keitai/i],
    ['kana_last', /(セイ|せい|姓).*(カナ|かな|フリガナ|ふりがな)|(カナ|かな|フリガナ|ふりがな|kana).*(セイ|せい|姓)|last_?name_?kana|kana_?(sei|last)|sei_?kana/i],
    ['kana_first', /(メイ|めい|名).*(カナ|かな|フリガナ|ふりがな)|(カナ|かな|フリガナ|ふりがな|kana).*(メイ|めい|名)|first_?name_?kana|kana_?(mei|first)|mei_?kana/i],
    ['kana', /フリガナ|ふりがな|カナ|かな|furigana|kana|yomi/i],
    ['last_name', /^姓$|^せい$|(お名前|氏名).*姓|姓.*(お名前|氏名)|last_?name|family_?name|^sei$|name_?sei|sei_?name|name1$|lname/i],
    ['first_name', /^名$|^めい$|(お名前|氏名).*名$|first_?name|given_?name|^mei$|name_?mei|mei_?name|name2$|fname/i],
    ['name', /氏名|お名前|名前|^name$|full_?name|your_?name|onamae|shimei/i],
    ['birth', /生年月日|誕生日|birth|bday/i],
    ['age', /年齢|年代|^age$/i],
    ['gender', /性別|gender|^sex$/i],
    ['occupation', /職業|ご職業|occupation|job/i],
  ];

  const kata2hira = (s) => (s || '').replace(/[ァ-ヶ]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0x60));
  const clean = (s) => (s || '').replace(/[\s\u3000*＊※]+|必須|任意/g, ' ').replace(/ +/g, ' ').trim();

  const isVisible = (el) => {
    const r = el.getBoundingClientRect();
    const st = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none';
  };

  const contextText = (el) => {
    // テーブル行の見出し / dl の dt / 直前のラベル的要素
    const tr = el.closest('tr');
    if (tr) {
      const th = tr.querySelector('th');
      if (th) return th.innerText.trim().slice(0, 40);
    }
    const dd = el.closest('dd');
    if (dd) {
      let p = dd.previousElementSibling;
      while (p && p.tagName !== 'DT') p = p.previousElementSibling;
      if (p) return p.innerText.trim().slice(0, 40);
    }
    let node = el;
    for (let i = 0; i < 3 && node; i++) {
      let prev = node.previousElementSibling;
      while (prev) {
        const t = (prev.innerText || '').trim();
        if (t && !prev.matches('input,select,textarea')) return t.slice(0, 40);
        prev = prev.previousElementSibling;
      }
      node = node.parentElement;
    }
    return '';
  };

  const ownText = (el) => {
    const parts = [];
    if (el.labels) for (const l of el.labels) parts.push(clean(l.innerText));
    for (const a of ['aria-label', 'placeholder', 'title', 'autocomplete', 'name', 'id']) {
      const v = el.getAttribute(a);
      if (v) parts.push(v);
    }
    return parts;
  };

  const classify = (texts) => {
    for (const t of texts) {
      for (const [key, re] of RULES) if (re.test(t)) return key;
    }
    return null;
  };

  // 規約同意など、意図的に触らない欄
  const SKIP = /captcha|recaptcha|同意|agree|規約|terms|privacy|メルマガ|newsletter|password|パスワード/i;

  const fields = [];
  const radiosSeen = new Set();
  for (const el of document.querySelectorAll('input, select, textarea')) {
    const type = (el.getAttribute('type') || el.tagName).toLowerCase();
    if (['hidden', 'submit', 'button', 'image', 'reset', 'file', 'checkbox', 'password'].includes(type)) continue;
    if (el.disabled || el.readOnly || !isVisible(el)) continue;
    const own = ownText(el);
    const ctxRaw = contextText(el);
    const ctx = clean(ctxRaw);
    if (SKIP.test(own.join(' ') + ' ' + ctx)) continue;
    if (type === 'radio') {
      if (radiosSeen.has(el.name)) continue;
      radiosSeen.add(el.name);
    }
    let key = classify(own);
    if (!key && ctx) key = classify([ctx]);
    // 「お名前」行の中のセイ/メイのような細分（ctx が kana で自分が姓/名）
    if (ctx && key && ['last_name', 'first_name'].includes(key) && /カナ|かな|フリガナ|ふりがな/.test(ctx)) {
      key = key === 'last_name' ? 'kana_last' : 'kana_first';
    }
    fields.push({ el, type, key, ctx, ctxRaw, own: own.join(' '), hint: own.join(' ') + ' ' + ctx, hiragana: /ふりがな|ひらがな|かな(?!カナ)/.test(own.join(' ') + ctx) && !/カナ|フリガナ/.test(own.join(' ') + ctx) });
  }

  // 同じキーが複数あるとき分割入力（郵便番号 3+4、電話 3 分割、氏名 姓+名 など）
  const groups = {};
  for (const f of fields) if (f.key) (groups[f.key] = groups[f.key] || []).push(f);

  const v = values;
  const splitDash = (s) => (s || '').split(/[-ー－‐]/);
  const birth = (v.birthday || '').split('-');
  const partOf = (key, f, idx, n) => {
    const kanaL = f.hiragana ? kata2hira(v.last_name_kana) : v.last_name_kana;
    const kanaF = f.hiragana ? kata2hira(v.first_name_kana) : v.first_name_kana;
    switch (key) {
      case 'email': case 'email_confirm': return v.email;
      case 'zip': return n >= 2 ? splitDash(v.zip)[idx] : (f.el.maxLength === 7 ? (v.zip || '').replace(/-/g, '') : v.zip);
      case 'tel': return n >= 2 ? splitDash(v.tel)[idx] : ((f.el.maxLength > 0 && f.el.maxLength <= 11) ? (v.tel || '').replace(/-/g, '') : v.tel);
      case 'prefecture': return v.prefecture;
      case 'city': return (groups.prefecture ? '' : v.prefecture) + v.city;
      case 'address1': return (groups.prefecture ? '' : v.prefecture) + (groups.city ? '' : v.city) + v.address1;
      case 'address2': return v.address2;
      case 'address': {
        const head = (groups.prefecture ? '' : v.prefecture) + (groups.city ? '' : v.city) + (groups.address1 ? '' : v.address1);
        const tail = groups.address2 ? '' : (v.address2 || '');
        if (n >= 2) return [head, tail][idx];
        return head + (tail ? ' ' + tail : '');
      }
      case 'last_name': return v.last_name;
      case 'first_name': return v.first_name;
      case 'name': return n >= 2 ? [v.last_name, v.first_name][idx] : v.last_name + ' ' + v.first_name;
      case 'kana_last': return kanaL;
      case 'kana_first': return kanaF;
      case 'kana': return n >= 2 ? [kanaL, kanaF][idx] : kanaL + ' ' + kanaF;
      case 'birth': {
        if (n >= 2) {
          const h = f.own || f.hint;
          if (/年|year|yyyy/i.test(h)) return birth[0];
          if (/月|month|mm/i.test(h)) return String(+birth[1]);
          if (/日|day|dd/i.test(h)) return String(+birth[2]);
          return [birth[0], String(+birth[1]), String(+birth[2])][idx];
        }
        return f.type === 'date' ? v.birthday : (v.birthday || '').replace(/-/g, '/');
      }
      case 'age': {
        if (!v.birthday) return '';
        const b = new Date(v.birthday), now = new Date();
        let age = now.getFullYear() - b.getFullYear();
        if (now < new Date(now.getFullYear(), b.getMonth(), b.getDate())) age--;
        return String(age);
      }
      case 'gender': return v.gender;
      case 'occupation': return v.occupation;
    }
    return '';
  };

  const fire = (el) => {
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    el.dispatchEvent(new Event('blur', { bubbles: true }));
  };
  const setNative = (el, val) => {
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, val);
  };
  const norm = (s) => (s || '').replace(/[\s　]/g, '').toLowerCase();

  const fillSelect = (el, val, key) => {
    const target = norm(val);
    let best = null;
    for (const o of el.options) {
      const t = norm(o.text), ov = norm(o.value);
      if (t === target || ov === target) { best = o; break; }
      if (!best && target && (t.startsWith(target) || (t && target.startsWith(t) && t.length >= 2))) best = o;
    }
    if (!best && key === 'age' && target) {
      // 「30代」「30〜34歳」等のレンジ
      const a = +target;
      for (const o of el.options) {
        const m = o.text.match(/(\d+)\D+(\d+)/), d = o.text.match(/(\d+)代/);
        if ((m && a >= +m[1] && a <= +m[2]) || (d && a >= +d[1] && a < +d[1] + 10)) { best = o; break; }
      }
    }
    if (!best) return false;
    el.value = best.value; fire(el); return true;
  };

  const fillRadio = (el, val) => {
    const target = norm(val);
    const radios = el.name ? document.querySelectorAll(`input[type=radio][name="${CSS.escape(el.name)}"]`) : [el];
    for (const r of radios) {
      const lab = norm((r.labels && r.labels[0] && r.labels[0].innerText) || r.value || (r.nextSibling && r.nextSibling.textContent));
      if (lab && target && (lab === target || lab.startsWith(target) || target.startsWith(lab))) {
        r.checked = true; r.click(); fire(r); return true;
      }
    }
    return false;
  };

  const report = { filled: [], unknown: [], needsAttention: [] };
  for (const [key, list] of Object.entries(groups)) {
    list.forEach((f, idx) => {
      const val = partOf(key, f, idx, list.length);
      if (val === undefined || val === null || val === '') return;
      const el = f.el;
      let ok = false;
      if (f.type === 'select' || el.tagName === 'SELECT') {
        if (el.selectedIndex > 0) return;
        ok = fillSelect(el, val, key);
      } else if (f.type === 'radio') {
        ok = fillRadio(el, val);
      } else {
        if (el.value) return; // 既に入力済みは上書きしない
        setNative(el, val); fire(el); ok = true;
      }
      if (ok) {
        el.style.outline = '3px solid #f5c400';
        el.style.background = '#fff8cc';
        report.filled.push(`${key}: ${val}`);
      } else {
        report.needsAttention.push(`${key}（選択肢が合わず未入力）`);
      }
    });
  }
  // 未入力の必須欄を赤でハイライト
  for (const f of fields) {
    const el = f.el;
    const empty = el.tagName === 'SELECT' ? el.selectedIndex <= 0 : (f.type === 'radio' ? !document.querySelector(`input[type=radio][name="${CSS.escape(el.name)}"]:checked`) : !el.value);
    const required = el.required || el.getAttribute('aria-required') === 'true' || /必須|\*|＊/.test(f.ctxRaw);
    if (empty && required && f.key !== 'address2') {
      el.style.outline = '3px solid #e53935';
      report.unknown.push((f.ctx || f.hint).trim().slice(0, 30) || '(ラベル不明)');
    }
  }
  return report;
}
