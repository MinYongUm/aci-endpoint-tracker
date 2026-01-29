# ACI Endpoint Tracker

Cisco ACI Fabric 내 Endpoint 위치를 추적하는 Python 도구입니다.

## 기능

- 전체 Endpoint 목록 조회
- Tenant별 Endpoint 통계
- MAC 주소로 위치 검색
- IP 주소로 위치 검색
- 연결된 노드/인터페이스 확인

## 설치
```
pip install -r requirements.txt
```

## 사용법

1. `config.yaml.example`을 `config.yaml`로 복사
2. APIC 정보 수정
3. 실행: `python endpoint_tracker.py`

## 출력 예시
```
============================================================
ACI Endpoint Tracker
============================================================

Total Endpoints: 748

[Endpoints by Tenant]
------------------------------------------------------------
  TenantA              : 203
  TenantB              : 161
  TenantC              : 115

============================================================
Search Result - IP: 192.168.1.100
============================================================

============================================================
Endpoint Detail
============================================================

  MAC Address:    00:50:56:XX:XX:XX
  IP Address:     192.168.1.100
  Tenant:         TenantA
  App Profile:    APP_SVR
  EPG:            EPG_SERVER
  Encap:          vlan-100
  Learning:       learned

  [Connected Path]
  ----------------------------------------
    Node: 101, Interface: eth1/10
```

## 환경

- Python 3.12.2
- Cisco ACI APIC