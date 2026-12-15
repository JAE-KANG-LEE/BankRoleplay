// Non-musical, low-level air noise. No audio files or microphone recording.
let room, air, arrivalTimer, utterance;
// Korean device voices by name (Edge "Microsoft InJoon Online (Natural)",
// Windows "Microsoft Heami", Chrome "Google 한국의" (a woman's voice), Apple
// "Yuna"…). A name with neither is unknown.
const FEMALE_VOICE =
  /sun.?hi|선희|선히|heami|혜미|헤아미|ji.?min|지민|yu.?jin|유진|soon.?bok|순복|seo.?hyeon|서현|yuna|유나|sora|소라|google 한국|female|woman|여성|여자/i;
const MALE_VOICE =
  /in.?joon|인준|hyun.?su|현수|bong.?jin|봉진|gook.?min|국민|min.?su|민수|\bmale\b|\bman\b|남성|남자/i;
const voiceGender = (v) =>
  FEMALE_VOICE.test(v?.name) ? "female" : MALE_VOICE.test(v?.name) ? "male" : "";
const clamp = (n, low, high) => Math.min(high, Math.max(low, n));
// Natural (cloud neural) voices first, then other network voices, then the
// system default, then the rest.
const voiceRank = (v) =>
  /natural|neural|premium|enhanced|online|자연/i.test(v.name)
    ? 3
    : !v.localService
      ? 2
      : v.default
        ? 1
        : 0;
// Only the best tier: Edge's SunHi (Natural) is never mixed with Heami.
const bestOf = (list) => {
  const top = Math.max(...list.map(voiceRank));
  return list.filter((v) => voiceRank(v) === top);
};
const AUTOPLAY_NOTE =
  "브라우저가 자동 재생을 막았어요. ‘다시 듣기’를 누르면 들려 드려요.";
function setRoom(on) {
  try {
    if (!on) {
      if (room) room.suspend().catch(() => {});
      return;
    }
    if (!room) {
      room = new AudioContext();
      const rate = room.sampleRate,
        buffer = room.createBuffer(1, rate * 6, rate);
      const samples = buffer.getChannelData(0);
      let smoothed = 0;
      for (let i = 0; i < samples.length; i++) {
        smoothed = 0.95 * smoothed + 0.05 * (Math.random() * 2 - 1);
        samples[i] = smoothed * 0.048;
      }
      air = room.createBufferSource();
      air.buffer = buffer;
      air.loop = true;
      air.connect(room.destination);
      air.start();
    }
    room.resume().catch(() => {});
  } catch {}
}
const glossary = [
  ["기본금리", "별도의 우대조건을 더하기 전 적용되는 금리예요."],
  [
    "최고금리",
    "안내된 조건을 모두 충족할 때 적용받을 수 있는 가장 높은 금리예요.",
  ],
  [
    "우대금리",
    "급여 이체 등 정해진 조건을 채울 때 기본금리에 더하는 금리예요.",
  ],
  [
    "%p · 퍼센트포인트",
    "두 비율의 차이를 나타내요. 3%에서 4%가 되면 1%p 오른 거예요.",
  ],
  ["정기예금", "목돈을 일정 기간 맡기는 예금이에요."],
  ["적금", "일정 기간에 걸쳐 돈을 나누어 넣고 모으는 상품이에요."],
  ["원리금", "처음 맡기거나 빌린 돈인 원금과 이자를 합한 금액이에요."],
  [
    "중도해지",
    "만기가 되기 전에 계약을 끝내는 거예요. 적용되는 금리를 따로 확인해야 해요.",
  ],
  ["만기", "약속한 계약 기간이 끝나는 시점이에요."],
  ["자동이체", "정해 둔 날짜와 조건에 따라 돈이 자동으로 이체되는 방식이에요."],
  [
    "환매",
    "펀드에 투자한 돈을 돌려받도록 요청하는 절차예요. 지급 시점은 상품별로 달라요.",
  ],
  ["원금손실", "투자한 돈보다 돌려받는 돈이 적어지는 일이에요."],
  ["펀드", "여러 투자자의 돈을 모아 운용하고 성과를 나누는 상품이에요."],
  [
    "상환",
    "빌린 돈을 갚는 일이에요. 일정을 정할 때 이자와 원금을 함께 살펴봐요.",
  ],
  ["변동금리", "약정에 따라 일정한 주기로 바뀔 수 있는 금리예요."],
  ["고정금리", "약정한 기간 동안 같은 수준으로 유지되는 금리예요."],
  [
    "보이스피싱",
    "전화로 다른 사람이나 기관을 사칭해 돈이나 정보를 빼내는 사기예요.",
  ],
  [
    "대리인",
    "다른 사람에게 권한을 받아 그 사람을 대신해 업무를 처리하는 사람이에요.",
  ],
  ["거치기간", "대출에서 원금을 갚기 전 이자만 내는 기간을 말해요."],
  ["잔금", "전체 대금에서 이미 낸 금액을 뺀 나머지 돈이에요."],
];
const normalizeTerm = value => value.normalize("NFKC").replace(/\s+/g,"").toLowerCase();
const simpleTerms = glossary.map(([title,description]) => ({key:normalizeTerm(title),title,description,topic:"쉬운 풀이",organization:"뱅크롤플"}));
const app = Vue.createApp({
  data: () => ({
    compact: document.body.classList.contains("classic"),
    parked: [],
    usage: null,
    leaving: false,
    arrival: false,
    ambient: false,
    tipIndex: 0,
    tutorialDone: false,
    confirmation: "",
    showPassword: false,
    word: "",
    entries:[], termError:false, termLoading:false,
    topic:"전체", termQuery:"", picked:"", displayCount:30,
    micFailed: false,
    waiting: "",
    failedOp: "",
    draftSaved: false,
    draftRestored: false,
    levels: { easy: "쉬움", normal: "보통", hard: "어려움" },
    guide: [
      [
        "창구에서 먼저 인사해요",
        "번호표를 내밀고 기다리면 “안녕하세요. 어떤 일로 오셨어요?”라고 물어보세요. 고객이 먼저 질문했다면 궁금한 부분부터 짚어 주세요.",
      ],
      [
        "맞는 말을 찾기 어려울 땐",
        "오른쪽 힌트에서 예시를 펼치고, 금융 용어를 찾아보세요. 선택지 모드에서는 문장을 골라 직접 고칠 수도 있어요.",
      ],
      [
        "끝은 직접 정해요",
        "답변을 보내야 고객이 반응해요. 왼쪽에서 이해도를 확인한 뒤 상담을 마쳐 보세요. 시간이 더 필요하면 잠시 보관해도 돼요.",
      ],
    ],
    nav: [
      ["home", "창구 근무"],
      ["practice", "개별 연습"],
      ["history", "훈련 기록"],
      ["glossary", "금융 용어사전"],
    ],
    view: location.pathname==="/glossary/" ? "glossary" : "home",
    loading: true,
    busy: false,
    showLog: false,
    error: "",
    history: [],
    catalog: [],
    report: null,
    selected: 0,
    active: null,
    ai: false,
    aiReady: false,
    account: "",
    modal: "",
    coach: null,
    coachKey: "",
    hintOpen: false,
    hintLoading: "",
    hintError: "",
    termsOpen: false,
    suggestion: null,
    suggestKey: "",
    suggestLoading: false,
    suggestError: "",
    pending: {},
    docs: [],
    join: false,
    username: "",
    password: "",
    draft: "",
    micNote: "",
    recognizer: null,
    listening: false,
    groupVoices: {},
    cloudSpeech: false,
    audioPlayer: null,
    audioURL: "",
    speechRun: 0,
    speechPending: false,
    cloudPaused: false,
    voiceNotice: "",
    category: "전체",
    sound: true,
    voices: [],
    voiceChoices: {},
    pace: 1,
    speaking: false,
  }),
  computed: {
    topics(){return ["전체",...new Set(this.entries.map(e=>e.topic))];},
    results(){return this.searchTerms(this.termQuery,this.topic,false);},
    currentTerm(){return this.results.find(e=>e.key===this.picked)||this.results[0];},
    terms(){return this.searchTerms(this.word,"전체",true).slice(0,12);},
    expression() {
      return this.active?.resolved ||
        this.client?.report?.outcome === "다음 행동 합의"
        ? 2
        : this.latest?.mood === "경계"
          ? 1
          : 0;
    },
    picture() {
      return (
        "/static/training/people/" +
        this.client.portrait +
        "-" +
        this.expression +
        ".webp"
      );
    },
    hintKey() {
      return [this.active?.id, this.active?.revision, this.ai].join("/");
    },
    // Suggestions belong to one customer line; a new reply hides them until
    // the banker asks again. Nothing is fetched automatically.
    termKey() {
      return [this.active?.id, this.active?.revision].join("/");
    },
    showTerms() {
      return (
        this.termsOpen && this.suggestKey === this.termKey && !!this.suggestion
      );
    },
    voiceId: {
      get() {
        return this.voiceChoices[this.client?.portrait] || "";
      },
      set(uri) {
        this.voiceChoices[this.client.portrait] = uri;
        try {
          localStorage.setItem(
            "brCustomerVoices",
            JSON.stringify(this.voiceChoices),
          );
        } catch {}
      },
    },
    autoVoice() {
      return this.voiceFor(this.client?.portrait ?? 0, this.client?.voice?.gender);
    },
    voiceLabel() {
      return this.cloudSpeech && !this.cloudPaused
        ? "서버 지정 음성" +
            (this.client?.voice?.server ? " · " + this.client.voice.server : "")
        : this.autoVoice?.name || "기기에 한국어 음성 없음";
    },
    categories() {
      return [...new Set(this.catalog.map((c) => c.category))];
    },
    visibleCases() {
      return this.category === "전체"
        ? this.catalog
        : this.catalog.filter((c) => c.category === this.category);
    },
    tab() {
      return this.view === "desk"
        ? "home"
        : this.view === "report"
          ? "history"
          : this.view;
    },
    client() {
      return this.active?.case;
    },
    latest() {
      return this.client?.events.at(-1);
    },
    ticket() {
      return String((this.active?.position || 0) + 1).padStart(3, "0");
    },
    today() {
      return new Date().toLocaleDateString("ko-KR");
    },
    mood() {
      return (
        {
          경계: "표정이 굳어졌어요",
          차분: "차분하게 듣고 있어요",
          집중: "설명을 기다리고 있어요",
        }[this.latest.mood] ||
        (this.latest.silent ? "첫 인사를 기다려요" : "첫 인사를 건넸어요")
      );
    },
    row() {
      return this.report?.rows[this.selected];
    },

    shifts() {
      return this.history.filter((s) => s.mode === "shift");
    },
    delta() {
      const i = this.shifts.findIndex((s) => s.id === this.report.id);
      const prev = this.shifts[i + 1];
      if (i < 0 || !prev || prev.held || this.report.held) return "—";
      const d = this.report.score - prev.score;
      return (d > 0 ? "+" : "") + d + "점";
    },
    visits() {
      return this.shifts.flatMap((s) => s.rows);
    },
    growth() {
      const totals = new Map();
      for (const h of this.shifts)
        for (const r of h.rows)
          for (const t of [...r.items, ...(r.common || [])]) {
            if (t.verdict === "판단 보류") continue;
            if (!totals.has(t.title))
              totals.set(t.title, { title: t.title, missed: 0, total: 0 });
            const g = totals.get(t.title);
            g.total++;
            if (t.verdict !== "충족") g.missed++;
          }
      return [...totals.values()]
        .filter((g) => g.missed)
        .sort((a, b) => b.missed - a.missed)
        .slice(0, 5);
    },
  },
  watch: {
    draft: {
      flush: "sync",
      handler(value) {
        const k = this.draftKey();
        if (!k) return;
        try {
          if (value) sessionStorage.setItem(k, value);
          else sessionStorage.removeItem(k);
          if (!value) this.draftRestored = false;
          this.draftSaved = !!value;
        } catch {
          this.draftSaved = false;
        }
      },
    },
    ambient() {
      this.roomState();
    },
    listening() {
      this.roomState();
    },
    view() {
      this.roomState();
    },
    sound(value) {
      try {
        localStorage.setItem("brSoundEnabled", String(value));
      } catch {}
    },
    hintKey() {
      this.hintError = "";
      if (this.hintOpen && this.view === "desk" && !this.client?.report) {
        this.hintOpen = false;
        this.toggleHint();
      } else this.hintOpen = false;
    },
  },
  async mounted() {
    try {
      this.tutorialDone = localStorage.getItem("brTour4") === "done";
      this.sound = localStorage.getItem("brSoundEnabled") !== "false";
      this.groupVoices =
        JSON.parse(localStorage.getItem("brGroupVoices") || "{}") || {};
      this.voiceChoices =
        JSON.parse(localStorage.getItem("brCustomerVoices") || "{}") || {};
      this.pace = Number(localStorage.getItem("brPace")) || 1;
    } catch {}
    if (window.speechSynthesis) {
      // Chrome and Edge fill the list after load; voiceschanged says when.
      this.loadVoices();
      speechSynthesis.addEventListener("voiceschanged", () => this.loadVoices());
    }
    window.addEventListener("pagehide", () => this.stopAudio());
    await this.run(async () => {
      await this.refresh();
      this.ai = this.aiReady;
    });
    this.loading = false;
    this.loadTerms();
  },
  methods: {
    async loadTerms(){
      if(this.termLoading)return;
      this.termLoading=true;
      try{
        const {entries}=await this.api("glossary");
        this.entries=Vue.markRaw(entries);
        this.termError=!entries.length;
      }catch{this.termError=true;}
      finally{this.termLoading=false;}
    },
    sourceLink(term){return "https://www.data.go.kr/data/"+term.source_id+"/fileData.do";},
    searchTerms(raw,topic,short){
      const q=normalizeTerm(raw);
      const rows=short ? [...simpleTerms,...this.entries] : this.entries;
      const matches=[[],[],[],[]],seen=new Set();
      for(const e of rows){
        if((topic!=="전체"&&topic!==e.topic)||seen.has(e.key))continue;
        const key=normalizeTerm(e.title);
        const rank=!q?0:e.key===q||key===q?0:key.startsWith(q)?1:key.includes(q)?2:normalizeTerm(e.description).includes(q)?3:-1;
        if(rank<0) continue;
        matches[rank].push(e);seen.add(e.key);
      }
      return matches.flat();
    },
    pickTopic(topic){this.topic=topic;this.picked="";this.displayCount=30;},
    loadVoices() {
      if (!window.speechSynthesis) return this.voices;
      const list = speechSynthesis
        .getVoices()
        .filter(
          (v) =>
            /^ko(?:[-_]|$)/i.test(v.lang) ||
            (!v.lang && /korean|한국/i.test(v.name)),
        )
        .sort((a, b) => voiceRank(b) - voiceRank(a));
      // voiceschanged repeats with the same list; keep the array stable.
      if (
        list.length !== this.voices.length ||
        list.some((v, i) => v.voiceURI !== this.voices[i]?.voiceURI)
      )
        this.voices = list.map((v) => Vue.markRaw(v));
      return this.voices;
    },
    // getVoices() is empty until the browser has loaded its list. Wait a
    // moment (event or poll; Safari never fires it) before giving up.
    waitVoices(ms = 2000) {
      if (!window.speechSynthesis || this.loadVoices().length)
        return Promise.resolve(this.voices);
      return new Promise((done) => {
        const began = Date.now();
        const poll = () =>
          this.loadVoices().length || Date.now() - began >= ms
            ? done(this.voices)
            : setTimeout(poll, 150);
        setTimeout(poll, 150);
      });
    },
    // Same gender first, then a voice whose name does not say its gender,
    // then any Korean voice (subtitles only when there is none); within that,
    // only the best quality tier, shared out between the customers.
    voiceFor(face, gender) {
      if (!this.voices.length) return null;
      gender ||= face % 2 === 0 ? "female" : "male";
      const preferred = this.groupVoices[gender];
      const chosen = this.voices.find((v) => v.voiceURI === preferred);
      if (chosen) return chosen;
      const same = this.voices.filter((v) => voiceGender(v) === gender);
      const unknown = this.voices.filter((v) => !voiceGender(v));
      const pool = bestOf(
        same.length ? same : unknown.length ? unknown : this.voices,
      );
      return pool[Math.floor(face / 2) % pool.length];
    },
    // Each customer keeps their own pitch and pace even when the device has
    // a single Korean voice. The server keeps them within 0.88-1.12 and
    // 0.90-1.08; on a voice of the other gender men lean low, women high.
    deviceTone(voice) {
      const tone = this.client?.voice || {};
      const gender =
        tone.gender || ((this.client?.portrait ?? 0) % 2 ? "male" : "female");
      let pitch = clamp(tone.pitch ?? 1, 0.88, 1.12);
      const heard = voiceGender(voice);
      if (heard ? heard !== gender : gender === "male")
        pitch =
          gender === "male"
            ? 0.88 + (pitch - 0.88) * 0.5
            : 1.12 - (1.12 - pitch) * 0.5;
      return {
        pitch: Math.round(pitch * 100) / 100,
        rate: clamp(tone.rate ?? 1, 0.9, 1.08),
      };
    },

    assignVoice(group, uri) {
      this.groupVoices[group] = uri;
      try {
        localStorage.setItem("brGroupVoices", JSON.stringify(this.groupVoices));
      } catch {}
    },
    sampleVoice(face) {
      const voice = this.voiceFor(face);
      if (!voice || !window.speechSynthesis) return;
      this.stopAudio();
      const line = new SpeechSynthesisUtterance(
        "안녕하세요. 오늘 상담을 받으러 왔어요.",
      );
      line.voice = voice;
      line.lang = "ko-KR";
      line.rate = this.pace;
      line.onerror = (e) => {
        if (!["interrupted", "canceled"].includes(e.error))
          this.error = "샘플 재생에 실패했어요. 다른 음성을 선택해 보세요.";
      };
      window.speechSynthesis.speak(line);
    },
    date(d) {
      return new Date(d).toLocaleString("ko-KR", {
        month: "long",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    },
    score(n) {
      return n == null ? "보류" : n + "점";
    },
    grade(s) {
      return s.held ? "보류" : s.grade + " 등급";
    },
    mode(s) {
      return {
        shift: "창구 근무",
        practice: "개별 연습",
        replay: "장면 재연습",
        demo: "발표 시연",
        partial: "중단한 근무",
      }[s.mode];
    },
    async api(route, data, wait = 58000) {
      const headers = {
        "Content-Type": "application/json",
        "X-CSRFToken":
          document.cookie
            .split("; ")
            .find((s) => s.startsWith("csrftoken="))
            ?.slice(10) || "",
      };
      const options =
        data === undefined
          ? {}
          : { method: "POST", headers, body: JSON.stringify(data) };
      const res = await fetch("/api/" + route, {
        ...options,
        signal: AbortSignal.timeout(wait),
      });
      if (res.status === 409) {
        await this.refresh();
        this.view = this.active ? "desk" : "history";
      }
      if (!res.ok) {
        const result = await res.json().catch(() => ({}));
        const failure = Error(
          result.error ||
            "요청을 확인할 수 없어요. 새로고침 후 다시 시도해 주세요.",
        );
        failure.status = res.status;
        failure.retry = result.retry;
        throw failure;
      }
      return route.endsWith("/speech") ? res.blob() : res.json();
    },
    async run(fn) {
      if (this.busy) return;
      this.busy = true;
      this.error = "";
      try {
        await fn();
      } catch (e) {
        this.error = e.message || "연결을 확인해 주세요.";
      } finally {
        this.busy = false;
      }
    },
    async refresh() {
      const data = await this.api("state");
      this.history = data.history;
      this.parked = data.parked;
      this.usage = data.usage;
      this.catalog = data.catalog;
      this.account = data.account;
      this.aiReady = data.ai;
      this.cloudSpeech = data.cloudSpeech;
      this.active = data.active;
      this.restore();
    },
    go(view) {
      if (this.busy) return;
      this.stop();
      this.error = "";
      clearTimeout(arrivalTimer);
      this.arrival = false;
      this.failedOp = "";
      if(view==="glossary" || this.view==="glossary"){
        window.history.replaceState(null,"",(view==="glossary"?"/glossary/":"/")+location.search);
      }
      this.view = view;
      window.scrollTo(0, 0);
    },
    accountDialog() {
      if (this.busy) return;
      if (this.account) {
        if (confirm("로그아웃할까요?")) this.auth("logout");
        return;
      }
      this.stop();
      this.modal = "account";
      this.error = "";
      this.$refs.modal.showModal();
    },
    auth(op) {
      this.run(async () => {
        await this.api("account", {
          op,
          name: this.username.trim(),
          confirmation: this.confirmation,
          password: this.password,
        });
        location.reload();
      });
    },
    roomState() {
      setRoom(this.view === "desk" && this.ambient && !this.listening);
    },
    draftKey() {
      return this.active && !this.client.report
        ? [
            "br4",
            this.active.id,
            this.active.position,
            this.client.events.length,
          ].join(".")
        : "";
    },
    clearDraft(id) {
      try {
        Object.keys(sessionStorage)
          .filter((k) => k.startsWith("br4." + id + "."))
          .forEach((k) => sessionStorage.removeItem(k));
      } catch {}
    },
    restore() {
      let value = "";
      try {
        value = sessionStorage.getItem(this.draftKey()) || "";
      } catch {}
      this.draft = value;
      this.draftSaved = !!value;
      // Shown once above the input; typing or sending hides it.
      this.draftRestored = !!value;
    },
    tutorial() {
      this.modal = "tour";
      this.tipIndex = 0;
      this.$refs.modal.showModal();
    },
    endTour() {
      this.tutorialDone = true;
      try {
        localStorage.setItem("brTour4", "done");
      } catch {}
      this.$refs.modal.close();
    },
    prepare(options = {}) {
      if (this.active && !options.mode) return this.open();
      this.pending = {
        mode: "shift",
        new: true,
        level: "normal",
        count: 4,
        answerMode: options.mode === "demo" ? "choice" : "free",
        ...options,
      };
      this.go("prepare");
      if (!this.tutorialDone && options.mode !== "demo") this.tutorial();
    },
    arrive(show) {
      clearTimeout(arrivalTimer);
      this.failedOp = "";
      this.word = "";
      this.micFailed = false;
      this.arrival =
        !!show && !matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (this.arrival) arrivalTimer = setTimeout(() => this.seated(), 1550);
      else this.seated();
    },
    seated() {
      clearTimeout(arrivalTimer);
      this.arrival = false;
      if (this.view === "desk") this.playLast();
    },
    open(options = {}) {
      this.stop();
      this.hintOpen = false;
      if (this.ambient) setRoom(true);
      this.run(async () => {
        const s = await this.api("shifts", { ...options, ai: this.ai });
        this.showLog = false;
        this.active = s;
        this.restore();
        this.view = "desk";
        this.micNote = "";
        window.scrollTo(0, 0);
        this.scroll();
        this.arrive(
          options.mode && !["replay", "resume"].includes(options.mode),
        );
        // Fetch the list once after switching desks, never on each answer.
        const data = await this.api("state");
        this.parked = data.parked;
        this.usage = data.usage;
      }).finally(() => this.roomState());
    },
    discard(record, op) {
      if (
        op === "stop" &&
        !confirm("여기서 중단할까요? 평가를 마친 고객의 기록만 남아요.")
      )
        return;
      if (
        op === "delete" &&
        !confirm("이 보고서와 대화 기록을 삭제할까요? 복구할 수 없어요.")
      )
        return;
      this.run(async () => {
        this.stop();
        clearTimeout(arrivalTimer);
        this.arrival = false;
        await this.api("shifts/" + record.id + "/discard", {
          op,
          revision: record.revision,
        });
        if (op !== "pause") this.clearDraft(record.id);
        await this.refresh();
        this.view = op === "delete" ? "history" : "home";
        window.scrollTo(0, 0);
      });
    },
    replaceClient() {
      if (confirm("현재 고객의 대화는 버리고 같은 순번에 새 고객을 받을까요?"))
        this.step("replace");
    },
    replay(n) {
      this.open({
        mode: "replay",
        position: this.selected,
        id: this.report.id,
        n,
      });
    },
    async display(id) {
      this.report = await this.api("read/" + id + "/report");
      this.selected = 0;
      this.view = "report";
      window.scrollTo(0, 0);
    },
    readReport(id) {
      this.run(() => this.display(id));
    },
    async toggleHint() {
      this.hintOpen = !this.hintOpen;
      const key = this.hintKey;
      if (!this.hintOpen || this.coachKey === key || this.hintLoading === key)
        return;
      this.hintLoading = key;
      this.hintError = "";
      try {
        const result = await this.api("shifts/" + this.active.id + "/hint", {
          revision: this.active.revision,
          ai: this.ai,
        });
        if (this.hintKey === key) {
          this.coach = result;
          this.coachKey = key;
        }
      } catch (e) {
        if (this.hintKey === key)
          this.hintError = e.message || "힌트를 다시 열어주세요.";
      } finally {
        if (this.hintLoading === key) this.hintLoading = "";
      }
    },
    async suggestTerms() {
      if (this.showTerms) {
        this.termsOpen = false;
        return;
      }
      const key = this.termKey;
      if (this.suggestLoading || !this.active) return;
      this.termsOpen = true;
      this.suggestError = "";
      if (this.suggestKey === key && this.suggestion) return;
      this.suggestLoading = true;
      try {
        const result = await this.api("read/" + this.active.id + "/terms");
        if (this.termKey === key) {
          this.suggestion = result;
          this.suggestKey = key;
        }
      } catch (e) {
        if (this.termKey === key)
          this.suggestError =
            e.message || "추천 용어를 불러오지 못했어요. 다시 눌러 주세요.";
      } finally {
        this.suggestLoading = false;
      }
    },
    lookUp(title) {
      this.word = title;
      if (this.$refs.lexicon) this.$refs.lexicon.open = true;
    },
    materials() {
      this.run(async () => {
        this.docs = (
          await this.api("read/" + this.active.id + "/materials")
        ).docs;
        this.modal = "docs";
        this.$refs.modal.showModal();
      });
    },
    send() {
      if (this.draft.trim() && !this.listening && !this.arrival)
        this.step("message");
    },
    step(op) {
      if (
        op === "finish" &&
        this.draft.trim() &&
        !confirm("작성 중인 답변을 보내지 않고 마칠까요?")
      )
        return;
      this.run(async () => {
        this.stop();
        this.failedOp = "";
        this.micFailed = false;
        this.waiting =
          op === "finish"
            ? "발언과 자료를 대조하고 있어요"
            : op === "message"
              ? "고객이 답변을 듣고 있어요"
              : "창구를 준비하고 있어요";
        const key = this.draftKey();
        let s;
        try {
          s = await this.api("shifts/" + this.active.id + "/" + op, {
            revision: this.active.revision,
            text: this.draft,
            ai: this.ai,
          });
        } catch (e) {
          if (
            this.active &&
            this.draftKey() === key &&
            ["message", "finish"].includes(op)
          )
            this.failedOp = op;
          throw e;
        } finally {
          this.waiting = "";
        }
        try {
          sessionStorage.removeItem(key);
        } catch {}
        this.draft = "";
        this.micNote = "";
        if (
          op === "next" &&
          !matchMedia("(prefers-reduced-motion: reduce)").matches
        ) {
          this.leaving = true;
          await new Promise((done) => setTimeout(done, 700));
          this.leaving = false;
        }
        if (s.done) {
          this.active = null;
          this.view = "history";
          await this.refresh();
          await this.display(s.id);
        } else {
          this.showLog = false;
          this.active = s;
          this.scroll();
          if (["next", "replace"].includes(op)) {
            this.hintOpen = false;
            this.arrive(true);
            window.scrollTo(0, 0);
          } else this.playLast();
        }
      });
    },
    scroll() {
      Vue.nextTick(() => {
        const log = this.$refs.log;
        if (log) log.scrollTop = log.scrollHeight;
      });
    },
    // Ends whatever the customer is saying, server audio or device voice,
    // and makes any late callback of that line a no-op.
    stopAudio() {
      this.speechRun++;
      this.releaseAudio();
      this.speechPending = false;
      this.speaking = false;
      window.speechSynthesis?.cancel();
    },
    releaseAudio() {
      if (this.audioPlayer) {
        const player = this.audioPlayer;
        player.onplaying = player.onended = null;
        player.pause();
        this.audioPlayer = null;
      }
      if (this.audioURL) URL.revokeObjectURL(this.audioURL);
      this.audioURL = "";
    },
    stop() {
      if (this.recognizer) {
        this.recognizer.onerror = null;
        this.recognizer.onresult = null;
        this.recognizer.onend = null;
        this.recognizer.abort();
      }
      this.recognizer = null;
      this.listening = false;
      this.stopAudio();
      this.voiceNotice = "";
    },
    toggleSound() {
      this.sound = !this.sound;
      this.stop();
      this.playLast();
    },
    async playLast(force = false) {
      if (
        this.listening ||
        this.arrival ||
        !this.client ||
        (this.latest?.silent && !this.client.report)
      )
        return;
      if (!force && !this.sound) return;

      const stopOnly = (this.speaking || this.speechPending) && force;
      this.stop();
      if (stopOnly) return;
      const run = this.speechRun;
      const text = this.client.report?.last || this.latest.text;
      try {
        localStorage.setItem("brPace", String(this.pace));
      } catch {}
      const manual = this.voices.find((v) => v.voiceURI === this.voiceId);
      if (this.cloudSpeech && !manual && !this.cloudPaused) {
        if (await this.playServer(run)) return;
        if (run !== this.speechRun) return;
      }
      await this.waitVoices();
      if (run !== this.speechRun) return;
      const voice =
        this.voices.find((v) => v.voiceURI === this.voiceId) || this.autoVoice;
      if (!voice || !window.speechSynthesis) {
        this.voiceNotice = (
          this.voiceNotice + " 이 기기에 한국어 음성이 없어 자막으로 안내해요."
        ).trim();
        return;
      }
      this.speakDevice(text, voice, run);
    },
    // true: handled (playing, or blocked by autoplay). false: use the device.
    async playServer(run) {
      this.speechPending = true;
      try {
        const data = await this.api(
          "shifts/" + this.active.id + "/speech",
          { revision: this.active.revision },
          20000,
        );
        if (run !== this.speechRun) return true;
        this.audioURL = URL.createObjectURL(data);
        const player = Vue.markRaw(new Audio(this.audioURL));
        this.audioPlayer = player;
        player.playbackRate = this.pace;
        player.onplaying = () => {
          if (run !== this.speechRun) return;
          this.speechPending = false;
          this.speaking = true;
        };
        player.onended = () => {
          if (run === this.speechRun) this.stopAudio();
        };
        await player.play();
        return true;
      } catch (error) {
        if (run !== this.speechRun) return true;
        this.releaseAudio();
        this.speechPending = false;
        this.speaking = false;
        if (error.name === "NotAllowedError") {
          this.voiceNotice = AUTOPLAY_NOTE;
          return true;
        }
        // Not configured, out of calls or a bad key: stay on the device
        // voice for this visit instead of asking the server every line.
        if (error.retry === false) this.cloudPaused = true;
        this.voiceNotice = error.status
          ? error.message
          : "서버 음성을 불러오지 못해 기기 음성으로 읽어 드려요.";
        return false;
      }
    },
    speakDevice(text, voice, run) {
      const synth = window.speechSynthesis;
      const tone = this.deviceTone(voice);
      const u = new SpeechSynthesisUtterance(
        text
          .replace(/%\s*p(?![a-z])/gi, " 퍼센트포인트")
          .replace(/%/g, " 퍼센트"),
      );
      u.voice = voice;
      u.lang = voice.lang || "ko-KR";
      u.pitch = tone.pitch;
      u.rate = clamp(this.pace * tone.rate, 0.5, 2);
      let watch;
      const done = () => {
        clearInterval(watch);
        if (run === this.speechRun) this.speaking = false;
      };
      u.onstart = () => {
        if (run === this.speechRun) this.speaking = true;
      };
      u.onend = done;
      u.onerror = (e) => {
        done();
        if (
          run !== this.speechRun ||
          ["interrupted", "canceled"].includes(e.error)
        )
          return;
        if (e.error === "not-allowed") this.voiceNotice = AUTOPLAY_NOTE;
        else
          this.error =
            "한국어 음성을 재생할 수 없어요. 기기의 음성 설정을 확인해 주세요.";
      };
      // Some engines never send onend; the wave must not keep moving.
      watch = setInterval(() => {
        if (run !== this.speechRun) clearInterval(watch);
        else if (this.speaking && !synth.speaking && !synth.pending) done();
      }, 500);
      utterance = u; // Chrome drops the callbacks of a collected utterance.
      // Chrome can lose a line queued right after cancel(); give it a beat.
      const start = () => run === this.speechRun && synth.speak(u);
      if (synth.speaking || synth.pending) setTimeout(start, 80);
      else start();
    },
    mic() {
      if (this.listening) {
        this.recognizer?.stop();
        return;
      }
      this.micFailed = false;
      const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!Rec) {
        this.micNote =
          "이 브라우저에서는 음성 인식을 사용할 수 없어요. 답변을 입력하거나 Chrome·Edge에서 다시 열어 주세요.";
        return;
      }
      this.stopAudio();
      const rec = new Rec();
      rec.lang = "ko-KR";
      rec.interimResults = false;
      this.recognizer = Vue.markRaw(rec);
      this.micNote =
        "브라우저 음성 인식이 처리합니다. 받아쓴 내용을 확인한 뒤 전달하세요.";
      rec.onresult = (e) => {
        this.micNote = "받아쓴 내용을 확인한 뒤 전송하세요.";
        this.draft = (this.draft + " " + e.results[0][0].transcript)
          .trim()
          .slice(0, 800);
      };
      rec.onerror = (e) => {
        this.micFailed = true;
        this.micNote =
          e.error === "not-allowed"
            ? "마이크 권한을 허용하거나 답변을 입력해 주세요."
            : "음성을 인식하지 못했어요. 다시 말하거나 입력해 주세요.";
      };
      rec.onend = () => {
        this.listening = false;
        this.recognizer = null;
      };
      try {
        rec.start();
        this.listening = true;
      } catch {
        this.micFailed = true;
        this.micNote = "마이크를 시작하지 못했어요. 텍스트로 답변할 수 있어요.";
      }
    },
  },
});
app.component("doc-list", {
  props: ["docs"],
  template:
    '<section class="document" v-for="d in docs"><small>{{d.kind || "보충 자료"}} · {{d.date || "기준일 미기재"}}</small><b>{{d.source}}</b><p>{{d.text}}</p><a v-if="d.url" :href="d.url" target="_blank" rel="noopener">출처 열기 ↗</a></section>',
});
app.mount("#app");
