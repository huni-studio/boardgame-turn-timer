/* =========================================================================
   billing-cdv-adapter.js — Google Play Billing 브리지 (capacitor-plugin-cdv-purchase)
   -------------------------------------------------------------------------
   · GitHub Actions에서 esbuild로 번들되어 www/billing-cdv-bundle.js 를 덮어씁니다.
       npx esbuild capacitor/billing-cdv-adapter.js --bundle --format=iife \
           --outfile=www/billing-cdv-bundle.js
   · 번들이 로드되면 window.BgtBillingAdapter 가 생기고,
     www/index.html 의 Billing 모듈이 자동 감지(js-adapter)해서 사용합니다.
   · 상품은 모두 "비소비성 1회성(NON_CONSUMABLE)" 입니다.
   · 상품 ID/가격(2026-12-22 확정):
       unlock_4p        3~4인 해제            1,900원
       unlock_6p        5~6인 전체 해제       2,900원
       upgrade_4p_to_6p 5~6인 업그레이드      1,000원 (unlock_4p 보유자 전용)
   · 참고 구현입니다. 최초 GitHub Actions 빌드 후 실기기(라이선스 테스터)로
     구매·복원·취소 흐름을 반드시 확인하세요.
   ========================================================================= */
import { store, ProductType, Platform, ErrorCode } from 'capacitor-plugin-cdv-purchase';

const PRODUCT_IDS = ['unlock_4p', 'unlock_6p', 'upgrade_4p_to_6p'];
let bootPromise = null;

function boot() {
  if (!bootPromise) {
    bootPromise = (async () => {
      store.register(
        PRODUCT_IDS.map((id) => ({
          id,
          type: ProductType.NON_CONSUMABLE,
          platform: Platform.GOOGLE_PLAY,
        }))
      );
      // 구매 승인 → 영수증 검증 → 완료(finish → Google Play acknowledge)
      store.when().approved((transaction) => transaction.verify());
      store.when().verified((receipt) => receipt.finish());
      await store.initialize([Platform.GOOGLE_PLAY]);
    })().catch((e) => {
      // 초기화 실패 시 다음 호출에서 다시 시도
      bootPromise = null;
      throw e;
    });
  }
  return bootPromise;
}

function ownedSkus() {
  return PRODUCT_IDS.filter((id) => {
    try { return store.owned(id); } catch { return false; }
  });
}

window.BgtBillingAdapter = {
  async getOwnedSkus() {
    await boot();
    return ownedSkus();
  },

  async purchase(sku) {
    if (!PRODUCT_IDS.includes(sku)) return { status: 'error', sku, message: '알 수 없는 상품입니다.' };
    await boot();
    const product = store.get(sku);
    const offer = product && typeof product.getOffer === 'function' ? product.getOffer() : null;
    if (!offer) return { status: 'error', sku, message: '상품 정보를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.' };
    const err = await offer.order();
    if (!err) return { status: 'purchased', sku };
    if (err.code === ErrorCode.PAYMENT_CANCELLED) {
      return { status: 'cancelled', sku, message: err.message || '' };
    }
    return { status: 'error', sku, message: err.message || '결제에 실패했습니다.' };
  },

  async restore() {
    await boot();
    try { await store.restorePurchases(); } catch (e) { /* 네트워크/스토어 오류 시 캐시 기준으로 반환 */ }
    return ownedSkus();
  },
};
