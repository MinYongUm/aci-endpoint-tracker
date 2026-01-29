# ============================================
# ACI Endpoint Tracker Tool
# 작성자: 엄민용
# 목적: ACI Fabric 내 Endpoint 위치 추적
# ============================================

import requests
import sys
import yaml
import re

# 한글 출력 깨짐 방지 (Windows 환경)
sys.stdout.reconfigure(encoding='utf-8')

# SSL 인증서 경고 메시지 비활성화
requests.packages.urllib3.disable_warnings()


# ============================================
# 설정 파일 로드
# ============================================
def load_config(config_path="config.yaml"):
    """
    config.yaml 파일에서 설정값 로드
    
    Args:
        config_path: 설정 파일 경로
    Returns:
        dict: 설정값 딕셔너리
    """
    with open(config_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


# ============================================
# API 함수 정의
# ============================================

def login(session, config):
    """
    APIC 로그인 함수
    
    Args:
        session: requests.Session 객체
        config: 설정값 딕셔너리
    Returns:
        bool: 로그인 성공 여부
    """
    apic = config["apic"]["host"]
    auth = {
        "aaaUser": {
            "attributes": {
                "name": config["apic"]["username"],
                "pwd": config["apic"]["password"]
            }
        }
    }
    resp = session.post(f"{apic}/api/aaaLogin.json", json=auth, verify=False)
    return resp.ok


def get_endpoints(session, config):
    """
    전체 Endpoint 목록 조회
    - fvCEp: Client Endpoint 클래스 (고정값)
    
    Args:
        session: 로그인된 세션 객체
        config: 설정값 딕셔너리
    Returns:
        list: Endpoint 목록
    """
    apic = config["apic"]["host"]
    resp = session.get(f"{apic}/api/class/fvCEp.json", verify=False)
    return resp.json()["imdata"]


def get_endpoint_paths(session, config):
    """
    Endpoint 경로 정보 조회
    - fvRsCEpToPathEp: Endpoint-Path 관계 클래스 (고정값)
    
    Args:
        session: 로그인된 세션 객체
        config: 설정값 딕셔너리
    Returns:
        list: Endpoint 경로 목록
    """
    apic = config["apic"]["host"]
    resp = session.get(f"{apic}/api/class/fvRsCEpToPathEp.json", verify=False)
    return resp.json()["imdata"]


def search_endpoint_by_mac(session, config, mac):
    """
    MAC 주소로 Endpoint 검색
    
    Args:
        session: 로그인된 세션 객체
        config: 설정값 딕셔너리
        mac: 검색할 MAC 주소
    Returns:
        list: 검색된 Endpoint 목록
    """
    apic = config["apic"]["host"]
    # MAC 주소 형식 통일 (소문자, 콜론 구분)
    mac_normalized = mac.lower().replace("-", ":")
    query = f'query-target-filter=eq(fvCEp.mac,"{mac_normalized}")'
    resp = session.get(f"{apic}/api/class/fvCEp.json?{query}", verify=False)
    return resp.json()["imdata"]


def search_endpoint_by_ip(session, config, ip):
    """
    IP 주소로 Endpoint 검색
    
    Args:
        session: 로그인된 세션 객체
        config: 설정값 딕셔너리
        ip: 검색할 IP 주소
    Returns:
        list: 검색된 Endpoint 목록
    """
    apic = config["apic"]["host"]
    query = f'query-target-filter=eq(fvCEp.ip,"{ip}")'
    resp = session.get(f"{apic}/api/class/fvCEp.json?{query}", verify=False)
    return resp.json()["imdata"]


# ============================================
# 분석 함수 정의
# ============================================

def parse_endpoint_info(endpoint):
    """
    Endpoint 정보 파싱
    
    Args:
        endpoint: Endpoint 데이터
    Returns:
        dict: 파싱된 Endpoint 정보
    """
    attr = endpoint["fvCEp"]["attributes"]
    dn = attr.get("dn", "")
    
    # DN에서 Tenant, AP, EPG 추출
    tenant = "unknown"
    app = "unknown"
    epg = "unknown"
    
    parts = dn.split("/")
    for part in parts:
        if part.startswith("tn-"):
            tenant = part.replace("tn-", "")
        elif part.startswith("ap-"):
            app = part.replace("ap-", "")
        elif part.startswith("epg-"):
            epg = part.replace("epg-", "")
    
    return {
        "mac": attr.get("mac", ""),
        "ip": attr.get("ip", ""),
        "tenant": tenant,
        "app_profile": app,
        "epg": epg,
        "encap": attr.get("encap", ""),
        "learning_source": attr.get("lcC", ""),
        "dn": dn
    }


def parse_endpoint_path(path):
    """
    Endpoint 경로 정보 파싱
    
    Args:
        path: 경로 데이터
    Returns:
        dict: 파싱된 경로 정보
    """
    attr = path["fvRsCEpToPathEp"]["attributes"]
    tdn = attr.get("tDn", "")
    
    # 노드 ID 추출
    node = "unknown"
    interface = "unknown"
    
    # 정규식으로 노드 추출
    node_match = re.search(r'paths-(\d+)', tdn)
    if node_match:
        node = node_match.group(1)
    
    # 정규식으로 인터페이스 추출 (eth1/1 형태)
    iface_match = re.search(r'\[(eth[\d/]+)\]', tdn)
    if iface_match:
        interface = iface_match.group(1)
    else:
        # vPC나 Port-Channel 형태 확인
        vpc_match = re.search(r'\[(.+)\]', tdn)
        if vpc_match:
            interface = vpc_match.group(1)
    
    return {
        "node": node,
        "interface": interface,
        "tdn": tdn
    }


def get_endpoint_summary(endpoints):
    """
    Endpoint 요약 통계
    
    Args:
        endpoints: Endpoint 목록
    Returns:
        dict: 요약 통계
    """
    tenant_count = {}
    epg_count = {}
    
    for ep in endpoints:
        info = parse_endpoint_info(ep)
        tenant = info["tenant"]
        epg = info["epg"]
        
        tenant_count[tenant] = tenant_count.get(tenant, 0) + 1
        epg_count[f"{tenant}/{epg}"] = epg_count.get(f"{tenant}/{epg}", 0) + 1
    
    return {
        "total": len(endpoints),
        "by_tenant": tenant_count,
        "by_epg": epg_count
    }


# ============================================
# 출력 함수 정의
# ============================================

def print_endpoint_summary(summary):
    """
    Endpoint 요약 출력
    
    Args:
        summary: 요약 통계 딕셔너리
    """
    print("=" * 60)
    print("ACI Endpoint Tracker")
    print("=" * 60)
    print(f"\nTotal Endpoints: {summary['total']}")
    
    print("\n[Endpoints by Tenant]")
    print("-" * 60)
    for tenant, count in sorted(summary["by_tenant"].items(), key=lambda x: x[1], reverse=True):
        print(f"  {tenant:<20} : {count}")


def print_endpoint_list(endpoints, title="Endpoint List", limit=20):
    """
    Endpoint 목록 출력
    
    Args:
        endpoints: Endpoint 목록
        title: 출력 제목
        limit: 출력 개수 제한
    """
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)
    
    if not endpoints:
        print("\nNo endpoints found.")
        return
    
    print(f"\n{'MAC':<20} {'IP':<16} {'Tenant':<15} {'EPG':<15}")
    print("-" * 60)
    
    for ep in endpoints[:limit]:
        info = parse_endpoint_info(ep)
        print(f"{info['mac']:<20} {info['ip']:<16} {info['tenant']:<15} {info['epg']:<15}")
    
    if len(endpoints) > limit:
        print(f"\n... and {len(endpoints) - limit} more endpoints")


def print_endpoint_detail(endpoint, paths=None):
    """
    Endpoint 상세 정보 출력
    
    Args:
        endpoint: Endpoint 데이터
        paths: 경로 정보 목록
    """
    info = parse_endpoint_info(endpoint)
    
    print("\n" + "=" * 60)
    print("Endpoint Detail")
    print("=" * 60)
    print(f"\n  MAC Address:    {info['mac']}")
    print(f"  IP Address:     {info['ip']}")
    print(f"  Tenant:         {info['tenant']}")
    print(f"  App Profile:    {info['app_profile']}")
    print(f"  EPG:            {info['epg']}")
    print(f"  Encap:          {info['encap']}")
    print(f"  Learning:       {info['learning_source']}")
    
    if paths:
        print(f"\n  [Connected Path]")
        print(f"  " + "-" * 40)
        for path in paths:
            path_info = parse_endpoint_path(path)
            print(f"    Node: {path_info['node']}, Interface: {path_info['interface']}")


def print_search_result(endpoints, paths, search_type, search_value):
    """
    검색 결과 출력
    
    Args:
        endpoints: 검색된 Endpoint 목록
        paths: 전체 경로 목록
        search_type: 검색 유형 (MAC/IP)
        search_value: 검색 값
    """
    print("\n" + "=" * 60)
    print(f"Search Result - {search_type}: {search_value}")
    print("=" * 60)
    
    if not endpoints:
        print(f"\nNo endpoint found for {search_type}: {search_value}")
        return
    
    for ep in endpoints:
        info = parse_endpoint_info(ep)
        
        # 해당 Endpoint의 경로 찾기
        ep_paths = []
        for path in paths:
            if info["dn"] in path["fvRsCEpToPathEp"]["attributes"].get("dn", ""):
                ep_paths.append(path)
        
        print_endpoint_detail(ep, ep_paths)


# ============================================
# 메인 실행부
# ============================================
if __name__ == "__main__":
    # 설정 파일 로드
    config = load_config()
    
    # 세션 생성
    session = requests.Session()
    
    # 로그인 시도
    if login(session, config):
        print("Login Success\n")
        
        # 1. 전체 Endpoint 조회
        endpoints = get_endpoints(session, config)
        paths = get_endpoint_paths(session, config)
        
        # 2. 요약 출력
        summary = get_endpoint_summary(endpoints)
        print_endpoint_summary(summary)
        
        # 3. Endpoint 목록 출력
        print_endpoint_list(endpoints)
        
        # 4. 검색 예시 (MAC)
        search_mac = "00:50:56:XX:XX:XX"
        results = search_endpoint_by_mac(session, config, search_mac)
        print_search_result(results, paths, "MAC", search_mac)
        
        # 5. 검색 예시 (IP)
        search_ip = "192.168.1.100"
        results = search_endpoint_by_ip(session, config, search_ip)
        print_search_result(results, paths, "IP", search_ip)
    else:
        print("Login Failed")