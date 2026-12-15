/*
 * WhatsAppX-GoNative iOS 5 Security.framework compatibility.
 * Standalone shim compiled ONLY for the legacy iOS 5 ARMv7 target.
 * No trust checks are skipped: SecTrustEvaluate is the real iOS 5 OS evaluator.
 * The caller's TLS hostname policy remains attached to SecTrustRef.
 * On failure a real CFErrorRef is returned, as expected by Go crypto/x509.
 * Do NOT build this for iOS >= 12 (the system supplies these symbols).
 */
#include <CoreFoundation/CoreFoundation.h>
#include <Security/Security.h>
#include <stdbool.h>

static void wxgn_ios5_trust_error(CFErrorRef *error, CFIndex status)
{
    if (error == NULL) return;
    const void *keys[1] = { kCFErrorLocalizedDescriptionKey };
    const void *values[1] = { CFSTR("iOS Security rejected the certificate chain") };
    CFDictionaryRef userInfo = CFDictionaryCreate(kCFAllocatorDefault,
                              keys, values, 1,
                              &kCFTypeDictionaryKeyCallBacks,
                              &kCFTypeDictionaryValueCallBacks);
    *error = CFErrorCreate(kCFAllocatorDefault,
                          CFSTR("com.whatsappx.gonative.legacytrust"),
                          status, userInfo);
    if (userInfo != NULL) CFRelease(userInfo);
}

/* iOS 12 API, implemented using iOS 5 API. */
bool SecTrustEvaluateWithError(SecTrustRef trust, CFErrorRef *error)
{
    if (error != NULL) *error = NULL;
    if (trust == NULL) {
        wxgn_ios5_trust_error(error, -50); /* errSecParam */
        return false;
    }
    SecTrustResultType result = kSecTrustResultInvalid;
    OSStatus status = SecTrustEvaluate(trust, &result);
    if (status == errSecSuccess &&
        (result == kSecTrustResultUnspecified || result == kSecTrustResultProceed)) {
        return true;
    }
    /* -67843 is Go crypto/x509's ErrSecNotTrusted, and fails closed. */
    wxgn_ios5_trust_error(error,
                          status == errSecSuccess ? -67843 : (CFIndex)status);
    return false;
}

/* iOS 15 API, implemented using the original iOS 5 certificate-chain API. */
CFArrayRef SecTrustCopyCertificateChain(SecTrustRef trust)
{
    if (trust == NULL) return NULL;
    CFIndex count = SecTrustGetCertificateCount(trust);
    if (count <= 0) return NULL;
    CFMutableArrayRef chain = CFArrayCreateMutable(kCFAllocatorDefault,
                                                   count, &kCFTypeArrayCallBacks);
    if (chain == NULL) return NULL;
    for (CFIndex i = 0; i < count; ++i) {
        SecCertificateRef cert = SecTrustGetCertificateAtIndex(trust, i);
        if (cert == NULL) {
            CFRelease(chain);
            return NULL;
        }
        CFArrayAppendValue(chain, cert); /* retains borrowed SecCertificateRef */
    }
    return chain; /* caller owns +1 retain */
}
