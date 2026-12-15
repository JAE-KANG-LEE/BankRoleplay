"""Convert the three official portal CSVs to a reproducible Django fixture.

Pass a folder containing files renamed to {public data ID}.csv.
"""
import collections
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata

SOURCES = [
    ("15163690","우체국금융개발원","2026-09-17","용어","설명"),
    ("15105396","예금보험공사","2022-08-25","용어","내용"),
    ("15135135","재정경제부","2024-09-05","경제용어","용어설명"),
]
TOPICS = [
    ("거래 안전","피싱|스미싱|피해|사기|사고등록|대포통장|이상거래|지급정지|본인확인|실명|OTP|개인정보|인증|고객확인|자금세탁|고유식별|보안|비밀번호|의심계좌|정보제공|payinfo|페이인포"),
    ("대출·신용","대출|신용|상환|채무|채권자|채권추심|차입|담보|부채|연체|부실|할부|대월|채권보전|회생|파산|변제|보증인|대위변제|저당|대차"),
    ("투자·자산","투자|주식|펀드|증권|신탁|배당|리스크|시장|환매|파생|매매|매도|매수|자산|사채|채권|국공채|코스닥|기준가|공정가치|수익률|자본|상장|지수|HTS|과표|운용|원금손실|금융상품|뮤추얼"),
    ("예금·이체","예금|저축|적금|금리|이자|이율|원금|계좌|송금|이체|결제|카드|수표|통장|입금|출금|이용료|수수료|인출|뱅크런|현금|지로|어음|전표|만기|납부|외화|통화|환전|환율|전신환|국제환|환시세|우편환|외환|스위프트|무통|인감|대금|전자금융|적립|휴면|영업일|불입|머니그램|결산|잔액|잔고|거치|거래|ISA|취급기관|월부금|자동화기기|요구불|원단위|예치|지급식|실명|납입액"),
    ("보험·연금","보험|연금|특약|해약|납입|약관|보장|환급금|수익자|급부금|공제금|부담금|실손|피공제자|계약자|계약일|주계약|보상금|배상책임|준비금|사업비|할인|갱신|부활|계약체결|계약관리|손해사정|납기|해지|청약|방카슈랑스|완전판매|가입증서|가입금액|금융소비자|적용기초율|납기|이율|순수보장"),
    ("법률·창구","압류|대리|신고|권리|공탁|동산|체납|집행|등기|청구|후견|상속|위임|증명서|확인서|질권|추심|보전처분|채권금액|법정|취소|계약|추징|지급|제적|진술최고|재산|반환|유류분|증여|인감|서명|명의|피상속|등본|법인|사업자|사업장|직계|재외국민|공과금|세액|유언|약정|서류|친권|본인서명|전부명령|외국인등록|면책|이해관계|자금|청산|변경신청|법률|의무|소송"),
    ("경제·세금","금융|과세|소득|세금|저축|재정|납세|절세|탈세|공제|증여세|세율|세제|세입|세출|원천징수|법인세|양도세|공시가격|소비자|사업소득|종합과세|과세표준|근로장려금|자녀장려금|결제원|가계|적립금|세무|세법|부가가치세|세전|세후"),
]

def norm(t):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", t)).casefold()

def build(folder):
    entries={}
    stats=collections.Counter()
    for sid,org,day,nfield,dfield in SOURCES:
        path=folder/(sid+".csv")
        print(org,hashlib.sha256(path.read_bytes()).hexdigest())
        with path.open("r",encoding="cp949",newline="") as f:
            for row in csv.DictReader(f):
                stats["rows"]+=1
                title=" ".join(row[nfield].split())
                desc=" ".join(row[dfield].split())
                k=norm(re.sub(r"\((?:[一-鿿豈-﫿]+|[A-Za-z ]+)\)$","",title))
                topic=next((label for label,pattern in TOPICS if re.search(pattern,k,re.I)),None)
                if not topic and sid!="15163690":
                    topic="경제·세금" if sid=="15135135" else "예금·이체"
                # Exclude old numeric caps, service-specific contact numbers, and medical vocabulary.
                if (not k or len(desc)<12 or not topic or
                    re.search(r"5천만|5,?000만|[0-9]억원|[0-9]억 원|\d{2,4}-\d{3,4}-\d{4}|\d{4}-\d{4}\b", desc)
                    or re.search(r"만원|한도는|을 지급하며",title)
                    or title in ("재적등본","한도계좌","비과세예금","비과세한도","장기주택마련저축","착오송금반환지원제도","압류금지채권","압류범위변경","해지가산세","해지추징세","자투리저축 서비스")
                    or (title == "주식" and sid=="15135135")):
                    stats["excluded"]+=1
                    continue
                if k in entries:
                    stats["duplicate"]+=1
                    continue
                entries[k]=dict(model="training.financialterm",pk=k,fields=dict(
                    title=title, description=desc, topic=topic, organization=org,
                    as_of=day, source_id=sid))
    if len(entries)<500: raise ValueError("정제된 용어가 500개 미만입니다.")
    ordered=[entries[k] for k in sorted(entries)]
    print(stats,len(entries),collections.Counter(r['fields']['organization'] for r in ordered))
    dest=Path(__file__).resolve().parents[1]/"training/fixtures/financial_terms.json"
    dest.write_text(json.dumps(ordered,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

if __name__=="__main__":
    build(Path(sys.argv[1]))
