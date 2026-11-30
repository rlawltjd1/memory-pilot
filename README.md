# 성공 기억의 재제시와 더 나은 경로 발견 실험

결과 보고서는 `REPORT.md`, 초기 설계 세부는 `EXPERIMENT.md`를 보십시오. 12회 장기 실험은 `python run.py H12` 와 `python run.py H12C3` 로 실행하며, 중단돼도 같은 명령으로 이어서 실행됩니다.

다음 실험(좌표 없는 재현) 계획과 실행 명령은 `PLAN_NOCOORD.md`에 있습니다.

A로 성공했다는 정확한 기록을 다시 보여주면 더 짧은 경로 B를 덜 찾는지, 그렇다면 제안·선택·실행 중 어느 단계에서 그런지를 GPT 에이전트로 측정합니다.

## 실행

```bash
pip install openai numpy
export OPENAI_API_KEY=...            # 클라우드 세션에서는 프록시가 키를 넣으므로 임의 값
python run.py validate               # 미로 24개 구조 검증
python run.py calibrate              # 1단계: 사전 보정 (상한 $0.5)
python run.py all                    # 2단계: 갈림길 추출 → 단계 진단 → 본 실행
python run.py dashboard              # 대시보드만 다시 생성
python run.py --mock all             # API 없이 무작위 에이전트로 파이프라인 시험
```

실행 중에는 `results/dashboard.html`이 15초마다 갱신됩니다. 중단 후 같은 명령을 다시 실행하면 끝난 단위는 건너뜁니다.

## 파일

| 파일 | 내용 |
|---|---|
| `config.py` | 모델, 단가, 예산 상한, 표본 수 |
| `maze.py` | 미로 3종 × 회전·반사 8종, 경로 A/B 추출, 환경 |
| `prompts.py` | 기억 템플릿 C1/C2/C3와 모든 프롬프트 |
| `llm.py` | OpenAI 호출, 비용 장부와 상한, 호출 로그, 모의 에이전트 |
| `runner.py` | 실험 4종: calibrate, junction, diagnose, main |
| `analysis.py` | 지표, 배치 단위 부트스트랩 CI, log-rank, 판단 기준 |
| `dashboard.py` | 단일 HTML 대시보드 |

## 결과 파일 (`results/`)

`calibrate/junction/diagnose/main.jsonl`(실험 결과), `calls.jsonl`(모든 호출의 토큰·비용·응답, 종류별 처음 30개는 프롬프트 포함), `ledger.json`(누적 비용), `status.json`(진행 상황), `dashboard.html`.
