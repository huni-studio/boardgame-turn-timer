#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
npx cap add android 로 생성된 android/app/build.gradle 에 릴리스 서명 설정을 주입합니다.
(android/key.properties 는 workflow가 미리 생성)

선택 환경변수
  VERSION_CODE  정수 (예: 1, 2, 3 ...) → versionCode 교체
  VERSION_NAME  문자열 (예: 1.0.0)     → versionName 교체
"""
import os
import pathlib
import re
import sys

GRADLE = pathlib.Path("android/app/build.gradle")


def main():
    if not GRADLE.exists():
        print("ERROR: android/app/build.gradle 이 없습니다. 먼저 'npx cap add android'를 실행하세요.")
        sys.exit(1)

    s = GRADLE.read_text(encoding="utf-8")

    if "keystoreProperties" not in s:
        # 1) android { } 앞에 key.properties 로더 + signingConfigs 삽입
        loader = (
            'def keystorePropertiesFile = rootProject.file("key.properties")\n'
            'def keystoreProperties = new Properties()\n'
            'if (keystorePropertiesFile.exists()) {\n'
            '    keystoreProperties.load(new FileInputStream(keystorePropertiesFile))\n'
            '}\n\n'
            'android {\n'
            '    signingConfigs {\n'
            '        release {\n'
            "            storeFile file(keystoreProperties['storeFile'])\n"
            "            storePassword keystoreProperties['storePassword']\n"
            "            keyAlias keystoreProperties['keyAlias']\n"
            "            keyPassword keystoreProperties['keyPassword']\n"
            "            storeType keystoreProperties['storeType']\n"
            '        }\n'
            '    }\n'
        )
        if "android {" not in s:
            print("ERROR: build.gradle 에서 'android {' 블록을 찾지 못했습니다.")
            sys.exit(1)
        s = s.replace("android {", loader, 1)

        # 2) buildTypes 안의 release { } 첫 줄에 signingConfig 추가
        m = re.search(r"buildTypes\s*\{", s)
        if not m:
            print("ERROR: buildTypes 블록을 찾지 못했습니다.")
            sys.exit(1)
        rel = s.find("release {", m.end())
        if rel == -1:
            # 흔한 변형: release {\n ... } 이 아닌 경우 buildTypes 블록 끝에 추가
            close = s.find("\n    }", m.end())
            s = s[:close] + '\n            signingConfig signingConfigs.release' + s[close:]
        else:
            nl = s.find("\n", rel)
            indent = "            "
            line_start = s.rfind("\n", 0, rel) + 1
            existing = s[line_start:rel]
            indent = "            "
            if existing.strip() == "":
                indent = existing + "    "  # release { 보다 한 단계 안쪽
            s = s[:nl + 1] + indent + "signingConfig signingConfigs.release\n" + s[nl + 1:]
        print("patched: signingConfig 추가")
    else:
        print("skip: 이미 서명 패치됨")

    # 3) versionCode / versionName (선택)
    vc = os.environ.get("VERSION_CODE", "").strip()
    vn = os.environ.get("VERSION_NAME", "").strip()
    if vc:
        s2 = re.sub(r"versionCode\s+\d+", f"versionCode {int(vc)}", s, count=1)
        print("versionCode ->", vc, "(changed)" if s2 != s else "(no change)")
        s = s2
    if vn:
        s2 = re.sub(r'versionName\s+"[^"]*"', f'versionName "{vn}"', s, count=1)
        print("versionName ->", vn, "(changed)" if s2 != s else "(no change)")
        s = s2

    GRADLE.write_text(s, encoding="utf-8")
    print("OK: android/app/build.gradle 갱신 완료")

    patch_keep_screen_on()
    patch_webview_text_zoom()
    patch_launcher_icons()
    patch_admob_manifest()



# ---------------------------------------------------------------------------
# v1.1: android 네이티브 화면 꺼짐 방지 (FLAG_KEEP_SCREEN_ON) 이중화
# ---------------------------------------------------------------------------
KEEP_SCREEN_ON_ACTIVITY = """package {pkg};

import android.os.Bundle;
import android.view.WindowManager;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {{
    @Override
    public void onCreate(Bundle savedInstanceState) {{
        super.onCreate(savedInstanceState);
        // FLAG_KEEP_SCREEN_ON: 웹뷰 wakeLock 이 풀려도 타이머 화면이 꺼지지 않게 네이티브로 이중 차단
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        // v1.1.1: 기기 시스템 글자 크기(fontScale)와 무관하게 디자인된 100% 크기로 고정
        if (getBridge() != null && getBridge().getWebView() != null) {{
            getBridge().getWebView().getSettings().setTextZoom(100);
        }}
    }}
}}
"""


def patch_keep_screen_on():
    """MainActivity.java 에 FLAG_KEEP_SCREEN_ON 추가 (이미 있으면 유지)."""
    hits = list(pathlib.Path("android/app/src/main/java").glob("**/MainActivity.java"))
    if not hits:
        print("WARN: MainActivity.java 를 찾지 못해 KEEP_SCREEN_ON 패치를 건너뜀")
        return
    target = hits[0]
    src = target.read_text(encoding="utf-8")
    if "FLAG_KEEP_SCREEN_ON" in src:
        print("skip: MainActivity 이미 FLAG_KEEP_SCREEN_ON 적용됨")
        return
    m = re.search(r"package\s+([\w.]+);", src)
    pkg = m.group(1) if m else "com.huni681.boardgametimer"
    if "onCreate" not in src:
        target.write_text(KEEP_SCREEN_ON_ACTIVITY.format(pkg=pkg), encoding="utf-8")
        print("patched: MainActivity FLAG_KEEP_SCREEN_ON 추가")
        return
    # onCreate 가 이미 있는 경우: super.onCreate(...) 다음 줄에 한 줄 삽입 + import 추가
    src2 = src.replace("import android.os.Bundle;", "import android.os.Bundle;\nimport android.view.WindowManager;", 1) if "import android.os.Bundle;" in src else src
    if "import android.view.WindowManager;" not in src2:
        src2 = src2.replace("import com.getcapacitor.BridgeActivity;", "import android.view.WindowManager;\n\nimport com.getcapacitor.BridgeActivity;", 1)
    src2 = re.sub(
        r"(super\.onCreate\([^)]*\);?)",
        r"\1\n        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);",
        src2, count=1,
    )
    target.write_text(src2, encoding="utf-8")
    print("patched: MainActivity onCreate 에 FLAG_KEEP_SCREEN_ON 삽입")


# ---------------------------------------------------------------------------
# v1.1.1: 안드로이드 WebView 글자 크기 고정 (기기 시스템 fontScale 무시, 항상 100%)
#   "내 미니앱은 글씨 크기가 적당한데 다른 핸드폰에서는 너무 클 수 있다" — 일부 기기의
#   시스템 글자 크기 설정이 WebView 렌더링을 그대로 확대하는 문제를 막는다.
# ---------------------------------------------------------------------------
TEXT_ZOOM_SNIPPET = (
    "        // v1.1.1: 기기 시스템 글자 크기(fontScale)와 무관하게 디자인된 100% 크기로 고정\n"
    "        if (getBridge() != null && getBridge().getWebView() != null) {\n"
    "            getBridge().getWebView().getSettings().setTextZoom(100);\n"
    "        }\n"
)


def patch_webview_text_zoom():
    """MainActivity.java 의 onCreate(super.onCreate 이후)에 setTextZoom(100) 삽입 (이미 있으면 유지)."""
    hits = list(pathlib.Path("android/app/src/main/java").glob("**/MainActivity.java"))
    if not hits:
        print("WARN: MainActivity.java 를 찾지 못해 setTextZoom 패치를 건너뜀")
        return
    target = hits[0]
    src = target.read_text(encoding="utf-8")
    if "setTextZoom(100)" in src:
        print("skip: MainActivity 이미 setTextZoom(100) 적용됨")
        return
    m = re.search(r"super\.onCreate\([^)]*\)\s*;", src)
    if not m:
        print("WARN: MainActivity 에서 super.onCreate(...); 를 찾지 못해 setTextZoom 패치를 건너뜀")
        return
    line_end = src.find("\n", m.end())
    if line_end == -1:
        src = src + "\n"
        line_end = len(src) - 1
    src = src[:line_end + 1] + TEXT_ZOOM_SNIPPET + src[line_end + 1:]
    target.write_text(src, encoding="utf-8")
    print("patched: MainActivity setTextZoom(100) 삽입")


# ---------------------------------------------------------------------------
# v1.1.1: 안드로이드 런처 아이콘을 '30' 앱 아이콘으로 고정
#   (npx cap add/sync 후 Capacitor 기본 아이콘으로 되돌아가지 않게 매 빌드 때 복사)
#   원본 키트: scripts/launcher_icons/ (build_tools/make_launcher_icons.py 가 생성)
# ---------------------------------------------------------------------------
def patch_launcher_icons():
    """scripts/launcher_icons/* → android/app/src/main/res/* (mipmap-* + values/ic_launcher_background.xml + anydpi-v26)."""
    src_root = pathlib.Path(__file__).resolve().parent / "launcher_icons"
    res = pathlib.Path("android/app/src/main/res")
    if not src_root.exists():
        print("WARN: scripts/launcher_icons 가 없어 런처 아이콘 패치를 건너뜀")
        return
    if not res.exists():
        print("WARN: android/app/src/main/res 가 없어 런처 아이콘 패치를 건너뜀")
        return
    count = 0
    for p in sorted(src_root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(src_root)
        if rel.name == "launcher_icons_preview.png" or rel.name.startswith("."):
            continue
        dst = res / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(p.read_bytes())
        count += 1
    print(f"patched: launcher icons copied ({count} files → android/app/src/main/res)")


# ---------------------------------------------------------------------------
# v1.2.0: Google AdMob App ID meta-data (AndroidManifest.xml)
#   com.google.android.gms.ads.APPLICATION_ID = ca-app-pub-9410430560418307~3183845616
#   이 meta-data 가 없으면 AdMob SDK 초기화 시 앱이 즉시 종료된다.
# ---------------------------------------------------------------------------
ADMOB_APP_ID = "ca-app-pub-9410430560418307~3183845616"


def patch_admob_manifest():
    target = pathlib.Path("android/app/src/main/AndroidManifest.xml")
    if not target.exists():
        print("WARN: AndroidManifest.xml 이 없어 AdMob meta-data 패치를 건너뜀")
        return
    src = target.read_text(encoding="utf-8")
    if "com.google.android.gms.ads.APPLICATION_ID" in src:
        print("skip: AdMob APPLICATION_ID meta-data 이미 존재")
        return
    meta = (
        '        <meta-data\n'
        '            android:name="com.google.android.gms.ads.APPLICATION_ID"\n'
        '            android:value="' + ADMOB_APP_ID + '" />\n\n'
    )
    idx = src.find("<activity")
    if idx == -1:
        print("WARN: <activity> 를 찾지 못해 AdMob meta-data 를 넣지 못함")
        return
    # <application ...> 여는 태그 바로 다음(첫 activity 앞)에 삽입
    line_start = src.rfind("\n", 0, idx) + 1
    src = src[:line_start] + "\n" + meta + src[line_start:]
    target.write_text(src, encoding="utf-8")
    print("patched: AndroidManifest.xml AdMob APPLICATION_ID meta-data 추가")


if __name__ == "__main__":
    main()
