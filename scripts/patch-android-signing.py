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


if __name__ == "__main__":
    main()
