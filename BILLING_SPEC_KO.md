# Google Play Billing 연동 명세 — 보드게임 턴 타이머

## 1. 상품 (2026-12-22 확정 · 3단계)

| 상품 ID | 이름 | 유형 | 가격(KR) | 해제 범위 | 비고 |
|---|---|---|---|---|---|
| `unlock_4p` | 3~4인 해제 | 일회성 · 비소비성 (NON_CONSUMABLE) | 1,900원 | 3·4인 | 2인은 무료 |
| `unlock_6p` | 5~6인 전체 해제 | 일회성 · 비소비성 | 2,900원 | 3·4·5·6인 | `unlock_4p` 포함 |
| `upgrade_4p_to_6p` | 5~6인 업그레이드 | 일회성 · 비소비성 | 1,000원 | 5·6인 추가 | **`unlock_4p` 보유자 전용** (UI에서만 노출) |

### 소유(Entitlement) 판정 규칙 (`www/index.html` 구현과 동일)
```text
unlocked4 = owned 에 unlock_4p | unlock_6p | upgrade_4p_to_6p 포함
unlocked6 = owned 에 unlock_6p | upgrade_4p_to_6p 포함
maxPlayers = unlocked6 ? 6 : unlocked4 ? 4 : 2
```

### 화면 분기
- **무료(아무것도 없음)**: 2인 활성 · 3~6인 버튼에 자물쇠 배지. 3/4인 탭 → 모달(3~4인 1,900원 카드 선택 + 5~6인 2,900원 카드 비교). 5/6인 탭 → 모달(2,900원 카드 선택 + 1,900원 카드 비교).
- **`unlock_4p` 보유**: 3·4인 해제 · 5·6인 잠금. 5/6인 탭(또는 상단 안내) → **업그레이드 1,000원** 단일 카드.
- **`unlock_6p`(또는 업그레이드) 보유**: 전체 해제, 잠금 없음.
- **`upgrade_4p_to_6p`는 `unlock_4p` 보유자에게만 노출** — Play 스토어가 구매 자격을 강제하지 않으므로 앱 UI가 유일한 가드입니다.

---

## 2. 웹앱 ↔ 네이티브 브리지 계약 (`www/index.html`의 `Billing` 모듈)

앱 시작 시 `Billing.mode()` 가 아래 4가지를 순서대로 감지합니다.

| 우선순위 | 감지 대상 | 모드 이름 | 사용처 |
|---|---|---|---|
| 1 | `window.AndroidBilling` (`addJavascriptInterface`) | `android-webview` | 순수 WebView 래퍼 |
| 2 | `window.Capacitor.Plugins.BgtBilling` | `capacitor-bgtbilling` | 자체 Capacitor 플러그인 (`native/BgtBillingPlugin.kt`) |
| 3 | `window.BgtBillingAdapter` | `js-adapter` | **권장 구성**: esbuild로 번들된 `capacitor-plugin-cdv-purchase` 브리지 |
| 4 | (없음) | `web-preview` | 웹 미리보기/PWA — 결제 시뮬레이션 + 안내 토스트 |

### 공통 메서드 계약 (모두 Promise/async)

| 메서드 | 반환 | 설명 |
|---|---|---|
| `getOwnedSkus()` | `string[]` | 현재 보유한 상품 ID 목록 (Play 스토어 조회) |
| `purchase(sku)` | `{ status, sku, message? }` | `status`: `purchased` \| `cancelled` \| `pending` \| `error` |
| `restore()` / `restorePurchases()` | `string[]` | Google 계정 기준 구매 복원 |

### 2-1. Android WebView 인터페이스 (`window.AndroidBilling`)
```kotlin
// MainActivity.kt (WebView 래퍼인 경우)
webView.addJavascriptInterface(AndroidBillingBridge(this, webView), "AndroidBilling")
```
```text
// JS → 네이티브 (동기/비동기)
AndroidBilling.getOwnedSkus()        // 반환: '["unlock_4p","unlock_6p"]' (JSON 문자열)
AndroidBilling.purchase(sku)         // 비동기. 완료 시 아래 콜백 호출
AndroidBilling.restorePurchases()    // 비동기. 완료 시 아래 콜백 호출

// 네이티브 → JS (main thread에서 evaluateJavascript)
window.BGTBilling.onPurchaseResult('{"sku":"unlock_6p","status":"purchased"}')
window.BGTBilling.onRestoreResult('{"skus":["unlock_4p","upgrade_4p_to_6p"]}')
```
- `purchase` 가 `USER_CANCELED` 로 끝나면 `{"status":"cancelled"}`, 보류 중이면 `{"status":"pending"}`, 오류는 `{"status":"error","message":"..."}`.
- 비소비성 상품은 구매 완료 후 반드시 **acknowledge** (3일 이내 미승인 시 Google이 자동 환불합니다).

### 2-2. 자체 Capacitor 플러그인 (`Capacitor.Plugins.BgtBilling`)
- `native/BgtBillingPlugin.kt` 참고 (Play Billing Library 8.3.0 기준).
- `getOwnedSkus()` → `{ skus: string[] }` / `purchase({ sku })` → `{ status, sku, message? }` / `restorePurchases()` → `{ skus: string[] }`

### 2-3. 권장 구성: `capacitor-plugin-cdv-purchase` → `window.BgtBillingAdapter`
`capacitor/billing-cdv-adapter.js` 가 다음처럼 매핑합니다 (esbuild IIFE 번들 → `www/billing-cdv-bundle.js`):

| 브리지 메서드 | cdv-purchase 호출 |
|---|---|
| `getOwnedSkus()` | `store.owned(id)` 필터 |
| `purchase(sku)` | `store.get(sku).getOffer().order()` → 오류 없음 = `purchased`, `ErrorCode.PAYMENT_CANCELLED` = `cancelled` |
| `restore()` | `store.restorePurchases()` 후 `store.owned(id)` |

초기화(모듈 로드 후 최초 1회):
```js
store.register([{ id: 'unlock_4p', type: ProductType.NON_CONSUMABLE, platform: Platform.GOOGLE_PLAY }, ...]);
store.when().approved(tx => tx.verify());
store.when().verified(receipt => receipt.finish());   // finish = Google Play acknowledge
await store.initialize([Platform.GOOGLE_PLAY]);
```

---

## 3. `app/build.gradle` 핵심 설정 메모

`npx cap add android` 가 만든 파일을 기준으로, `scripts/patch-android-signing.py` 가 서명만 주입합니다.

```groovy
// (1) 릴리스 서명 (스크립트가 자동 주입)
def keystorePropertiesFile = rootProject.file("key.properties")
def keystoreProperties = new Properties()
if (keystorePropertiesFile.exists()) {
    keystoreProperties.load(new FileInputStream(keystorePropertiesFile))
}

android {
    namespace "com.huni681.boardgametimer"
    compileSdk rootProject.ext.compileSdkVersion   // API 36+ (2026-08-31부터 신규 앱 필수)

    defaultConfig {
        applicationId "com.huni681.boardgametimer"  // Play 첫 업로드 후 변경 불가
        minSdkVersion rootProject.ext.minSdkVersion          // Capacitor 기본 23
        targetSdkVersion rootProject.ext.targetSdkVersion    // API 36+
        versionCode 1                                        // 업로드마다 +1
        versionName "1.0.0"
    }

    signingConfigs {
        release {
            storeFile file(keystoreProperties['storeFile'])
            storePassword keystoreProperties['storePassword']
            keyAlias keystoreProperties['keyAlias']
            keyPassword keystoreProperties['keyPassword']
        }
    }

    buildTypes {
        release {
            signingConfig signingConfigs.release
            minifyEnabled false
            proguardFiles getDefaultProguardFile('proguard-android.txt'), 'proguard-rules.pro'
        }
    }
}

dependencies {
    // 기성 플러그인(capacitor-plugin-cdv-purchase) 사용 시:
    //   npx cap sync android 가 자동으로 Gradle 모듈을 연결합니다 (수동 의존성 추가 불필요).
    //   플러그인이 Google Play Billing Library 8.3 계열을 포함합니다.
    //
    // 자체 플러그인(native/BgtBillingPlugin.kt)을 쓰는 경우에만:
    // implementation "com.android.billingclient:billing-ktx:8.3.0"
}
```

체크 포인트
- `android/variables.gradle` 의 `compileSdkVersion` / `targetSdkVersion` 이 **36 이상**인지 빌드 로그에서 확인.
- `AndroidManifest.xml` 에 `com.android.vending.BILLING` 권한이 병합되었는지 확인 (플러그인/라이브러리가 자동 병합).
- `versionCode` 는 Play에 올릴 때마다 반드시 증가, `applicationId` 는 첫 업로드 후 불변.
- 서명 파일(`upload-key.jks`, `key.properties`)은 **저장소에 커밋 금지** (`.gitignore` 포함).

---

## 4. 구매 흐름 (Play Billing)

```text
[앱] 사용자가 "구매하기 · 2,900원" 탭
  → Billing.purchase('unlock_6p')
  → [네이티브] Play Billing launchBillingFlow(상품 조회 → 결제 시트)
  → 사용자 결제 승인
  → onPurchasesUpdated(PURCHASED)
       1) purchaseToken 으로 acknowledgePurchase()  (또는 cdv-purchase의 receipt.finish())
       2) JS에 { status:'purchased', sku } 반환
  → [앱] ownedSkus 에 sku 추가·localStorage 캐시 저장
        → renderSetup() : 잠금 배지 제거, 인원 버튼 활성, PRO 배지·토스트 표시
  → 취소: USER_CANCELED → { status:'cancelled' } → "결제가 취소되었습니다."
```

복원 흐름: 모달의 **"구매 복원"** → `restore()` → Play에 저장된 구매 목록 조회 → ownedSkus에 병합 → UI 갱신. (앱 시작 시에도 자동으로 `syncFromStore()` 실행)

### 앱 시작 시 동기화
`Billing.syncFromStore()` 가 네이티브 모드에서 `getOwnedSkus()` 를 호출해 `localStorage['bgt.owned']` 캐시와 병합합니다. 웹 미리보기 모드에서는 로컬 캐시만 사용합니다.

---

## 5. 테스트 체크리스트 (Play Console)

- [ ] Play Console > 설정 > **라이선스 테스터** 에 테스터 Google 계정 등록 (보통 계정 소유자 이메일 포함)
- [ ] 비공개 테스트 트랙의 `.aab` 설치 후:
  - [ ] 무료 2인: 잠금 배지 4개, 2인으로 게임 시작·턴 넘김 정상
  - [ ] 3인 탭 → 모달에 `3~4인 해제 1,900원` 선택 강조 + `5~6인 전체 해제 2,900원` 비교 카드 표시
  - [ ] `unlock_4p` 테스트 구매(테스트 카드, $0) → 3·4인 해제, 5·6인 잠금, PRO · 4인 배지
  - [ ] 6인 탭 → 업그레이드 1,000원 카드 → `upgrade_4p_to_6p` 테스트 구매 → 6인까지 해제
  - [ ] 결제 시트 취소 → "결제가 취소되었습니다." 토스트, 상태 변화 없음
  - [ ] 앱 삭제 후 재설치 → "구매 복원" → 해제 상태 복원
  - [ ] 같은 Google 계정 다른 기기에서 복원 확인
  - [ ] Play Console > 주문에서 테스트 구매 취소(환불) 후 앱 재실행 시 상태 확인
- [ ] 상품 가격 표시: 앱 내 표시 가격은 1,900 / 2,900 / 1,000원 고정 문구이며, 실제 결제 시트 가격은 Google Play가 국가별 가격을 표시합니다. (국내 가격 동일하게 설정)

---

## 6. 알려진 제약

1. **업그레이드 자격(eligibility)**: Google Play에는 "이미 A를 산 사람만 B를 살 수 있다"는 상품 단위 제한이 없습니다. 앱 UI에서 `unlock_4p` 보유 시에만 `upgrade_4p_to_6p` 를 노출하는 방식으로 처리합니다.
2. **가격 문구**: 앱 내 카드/버튼의 가격(1,900·2,900·1,000원)은 고정 문구입니다. 나중에 가격을 바꾸면 Play Console 상품 가격과 `www/index.html`의 `PRODUCTS`·`STORE_LISTING_KO.md` 를 함께 수정해야 합니다.
3. **환불**: 비소비성 상품은 사용자 요청으로 Google Play가 환불하며, 환불 시 다음 `getOwnedSkus()` 조회에서 소유 목록에서 빠집니다. (앱 시작 시 동기화)
4. **웹 미리보기 모드**: `window.AndroidBilling`·`BgtBilling`·`BgtBillingAdapter` 가 없는 브라우저에서는 구매가 "체험 모드"로 시뮬레이션됩니다. (실제 출시 `.aab` 에서는 번들된 브리지가 로드되어 실제 결제가 동작)
