# Software-Capstone2

## 빠른 시작 (Docker Compose)

### 전체 실행

```bash
# 전체 서비스 빌드 및 실행
docker compose up --build

# 백그라운드 실행
docker compose up --build -d

# 서비스 종료
docker compose down
```

| 서비스 | 주소 |
|--------|------|
| 프론트엔드 | http://localhost:5173 |
| 백엔드 API | http://localhost:8000 |
| HE 추론 서버 | http://localhost:8001 |

### 모듈별 개별 빌드 및 실행

```bash
# HE 추론 서버만
docker compose up --build he

# 백엔드만
docker compose up --build backend

# 프론트엔드만
docker compose up --build frontend
```

> 백엔드는 HE 서버에 의존하므로, 백엔드 단독 실행 시 HE 서버가 먼저 떠 있어야 합니다.

---

**주제:** 동형암호를 이용한 사생활 보호 인바디 분석 웹 서비스

**개발 순서:** 기획 및 설계 → 코어 개발 → 시스템 통합 → 최적화 및 테스트

## 역할 분담

| 구분 | 담당 |
|------|------|
| **백엔드 (1)** | 암호문 통신 REST API, 동형암호 신경망 추론 모듈 서버 이식·통합 |
| **프론트엔드 (1)** | 클라이언트 키 생성·암호화, 서버 응답 복호화, 규칙 기반 솔루션 UI/UX |
| **AI·동형암호 (2)** | 초경량 신경망 학습, 활성화 다항식 근사, 가중치 추출, HE 기반 암호문 추론 모듈 |

## 폴더 구조

```
Software-Capstone2/
├── Docs/                    # 문서
│   ├── Requirements/
│   ├── Architecture/
│   └── Weekly-Plans/
├── Backend/                 # 백엔드 (REST API, HE 추론 서버 연동)
│   ├── Src/
│   │   ├── api/
│   │   ├── he/
│   │   └── config/
│   └── Tests/
├── Frontend/                # 프론트엔드 (브라우저 키·암복호화, UI)
│   ├── Src/
│   │   ├── crypto/
│   │   ├── components/
│   │   ├── services/
│   │   └── assets/
│   ├── Public/
│   └── Tests/
├── AI-HE/                   # AI 모델링·동형암호 연산
│   ├── Datasets/            # 데이터 수집·전처리 스크립트
│   ├── Training/            # 신경망 설계·학습·가중치 추출
│   ├── HE-Inference/        # 다항식 근사·HE 라이브러리 추론 모듈
│   └── Notebooks/           # 실험·성능 테스트 노트북
├── Data/                    # 로컬 데이터 (Raw/Processed, Git 제외)
├── Scripts/
├── Infra/
│   └── Docker/
└── Tests/
    ├── integration/
    └── e2e/

```
> 깃헙에 올리기 애매한 대용량 파일들은 Data/ 폴더에 넣어주세요

## 주차별 개발 계획 (요약)

| 기간 | 내용 |
|------|------|
| **1~2주** | 요구사항·아키텍처·환경 설정, 보건의료 데이터셋 수집·전처리, HE 라이브러리 기초 성능 테스트 |
| **3~6주** | 초경량 신경망·활성화 다항식 근사, HE 덧셈/곱셈 추론 모듈, 백엔드 API, 브라우저 암복호화, 규칙 로직 |
| **7~9주** | 프론트·백엔드 결합, 파이프라인 테스트, 미세 오차 분석·파라미터 조정 |
| **10~11주** | 통신·연산 지연 최적화, 로딩·예외 UI, 최종 보고서·PPT |
