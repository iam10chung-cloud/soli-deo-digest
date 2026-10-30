Soli Deo — 가톨릭 주간 큐레이션
쏟아지는 정보 속에서 가톨릭적 시각으로 세상을 읽는 가장 빠른 길

매주 토요일 아침, 그 주의 가톨릭 기사·칼럼·묵상 글 가운데 주간 테마에 맞는 여섯 편을 골라 큐레이터 노트를 붙여 이메일로 보냅니다. 수집기가 아니라 편집자입니다 — 수백 건을 모아 대부분을 버리고, 톤이 맞는 6편만 남겨 테마를 붙입니다.

한 주의 흐름
에디터 (주중): concept.txt 에 이번 주 테마와 검색어를 쓰고, 표지 사진을 assets/ 에 올려 cover.txt 로 지정합니다.
시스템 (금요일 23:00 UTC = 토요일 08:00 KST): 수집 → 톤 필터 → 중복 제거 → 3섹션 편성 → 문구 생성 → 이메일 발송.
섹션 구성 (각 2건)
이주의 메인 테마 (Thema Pick) — 주간 테마에 가장 부합하는 글
시선과 생각 (Society & Church) — 세상 속 교회의 목소리
영성과 삶 (Spirituality & Life) — 묵상·전례·신앙생활
주요 파일
파일	역할
concept.txt	이번 주 테마·검색어·다음 주 예고 (매주 수정)
cover.txt	표지 사진·문구 지정
life_digest.py	실행 스크립트
.github/workflows/weekend-digest.yml	토요일 아침 자동 발송 스케줄
명령
Copypython life_digest.py --dry-run --explain   # 수집·선별 리포트만
python life_digest.py --check-key           # LLM 키 점검
python life_digest.py --show-cover          # 표지 지정 진단
Soli Deo — 오직 하느님께.
