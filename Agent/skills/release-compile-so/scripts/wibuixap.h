/* ---- wibuixap.h -----------------------------------------------------------
 * WIBU Universal Protection Interface (WUPI), ANSI/Microsoft C header file.
 * (C) Copyright 2006-2014 by WIBU-SYSTEMS AG
 * D-76137 Karlsruhe, Germany
 * Version 9.10 of 2014Mar13
 * ---------------------------------------------------------------------------
 */

#if !defined(_INC_WIBU_IXAP)
#define _INC_WIBU_IXAP

#if defined(__cplusplus)

#include <exception>

namespace wibu {
#endif

/* user defined functions/data to be encrypted/decrypted with WUPI */
#if defined(_MSC_VER) && (_MSC_VER > 0)
#if _MSC_VER > 1200
#define WUPIDECLFUNC __declspec(noinline dllexport)
#define WUPIDECLDATA __declspec(dllexport)
#else
#define WUPIDECLFUNC __declspec(dllexport)
#define WUPIDECLDATA __declspec(dllexport)
#endif
#elif defined(__MINGW32__)
#define WUPIDECLFUNC __declspec(dllexport)
#define WUPIDECLDATA __declspec(dllexport)
#elif defined(__BORLANDC__)
#define WUPIDECLFUNC __declspec(dllexport)
#define WUPIDECLDATA __declspec(dllexport)
#elif defined(__GNUC__)
#define WUPIDECLFUNC __attribute__((visibility("default"), noinline))
#define WUPIDECLDATA __attribute__((visibility("default")))
#else
#define WUPIDECLFUNC
#define WUPIDECLDATA
#endif

#if defined(__cplusplus)
#define WibuPrefix(name) name
#else
#define WibuPrefix(name) Wibu##name
#endif

/* ------------------------
   WUPI license description
   ------------------------
*/

/* license item identifiers */
enum _tagUpiLicense {
  WibuPrefix(UpiLicenseNone) = 0x0000,
  WibuPrefix(UpiLicenseWibuKey) = 0x0100,
  WibuPrefix(UpiLicenseCodeMeter) = 0x0200,
  WibuPrefix(UpiLicenseCodeMeterAct) = 0x0400,
  WibuPrefix(UpiLicenseFixKey) = 0x0800,
  WibuPrefix(UpiLicenseMask) = 0x0f00
};

/* general error codes */
enum _tagUpiError {
  WibuPrefix(UpiErrorNoError) = 0,
  WibuPrefix(UpiErrorNoDefaultLicense) = -1,
  WibuPrefix(UpiErrorLicenseNotFound) = -2,
  WibuPrefix(UpiErrorFunctionNotFound) = -3,
  WibuPrefix(UpiErrorRuntimeTooOld) = -4,
  WibuPrefix(UpiErrorDebuggerDetected) = -5,
  WibuPrefix(UpiErrorLicenseModuleNotLoaded) = -6,
  WibuPrefix(UpiErrorInfoNotAvailable) = -7,
  WibuPrefix(UpiErrorLicenseNotAllocated) = -8,
  WibuPrefix(UpiErrorNoPublicKeyFound) = -9,
  WibuPrefix(UpiErrorDataNotPrepared) = -10,
  WibuPrefix(UpiErrorIxEngineNotInitialized) = -11,
  WibuPrefix(UpiErrorIxCouldNotMoveFunction) = -12,
  WibuPrefix(UpiErrorActionNotPossible) = -13,
  WibuPrefix(UpiErrorCodeMovingDataInvalid) = -14,
  WibuPrefix(UpiErrorUseWupiDecryptCodeId2) = -15,
  WibuPrefix(UpiErrorStateIdOverflow) = -16,
  WibuPrefix(UpiErrorNoBlurryBoxHandleAvailable) = -17,
  WibuPrefix(UpiErrorCodeMovingIxRangeNotFound) = -18,
  WibuPrefix(UpiErrorLicenseModuleBusy) = -19,
  WibuPrefix(UpiErrorCommandNotUsable) = -20,
  WibuPrefix(UpiErrorNotImplemented) = -100,
  WibuPrefix(UpiErrorDeprecated) = -101
};

#if defined(__cplusplus)

} /* namespace wibu */

#define WupiException MapElementNotFound_t_

class WupiException : public std::exception {
public:
  WupiException(int nError)
    : mnError(nError)
  {
  }
  int GetError() const { return mnError; }

private:
  int mnError;
};

#if defined(_WIN64) || defined(__LP64__)
#define WFAST_CALL
#elif defined(__GNUC__) && (__GNUC__ >= 4)
#define WFAST_CALL __attribute__((fastcall))
#else
#define WFAST_CALL __fastcall
#endif

#if defined(_MAC)

#define WUPI_INITIALISE                                                                       \
  WUPIDECLFUNC void WFAST_CALL IXFFFFECX(int nErrorCode) { throw WupiException(nErrorCode); } \
  namespace {                                                                                 \
  struct IXFFFFECY {                                                                          \
    IXFFFFECY()                                                                               \
    {                                                                                         \
      if ((uintptr_t)this == 1) {                                                             \
        IXFFFFECX(0);                                                                         \
      }                                                                                       \
    }                                                                                         \
  } IXFFFFECY__;                                                                              \
  }

#else

#define WUPI_INITIALISE \
  WUPIDECLFUNC void WFAST_CALL IXFFFFECX(int nErrorCode) { throw WupiException(nErrorCode); }

#endif

#if defined(__cplusplus)
#define WIBU_ENABLE_PLUGIN_MODE \
  extern "C" { WUPIDECLFUNC int Wibu_IsModuleLoaded() { return 1; } }
#else
#define WIBU_ENABLE_PLUGIN_MODE \
  WUPIDECLFUNC int Wibu_IsModuleLoaded() { return 1; }
#endif

#endif

#if defined(__cplusplus)
extern "C" {
#endif

/* ===========================================================================
============== WIBU Universal Protection Interface (WUPI) ====================
 ===========================================================================*/

/* define calling convention */
#if defined(_WIN32) && !defined(_WIN64)
#define WupiCall __cdecl
#define WupiStandard __stdcall
#else
#define WupiCall
#define WupiStandard
#endif

#if defined(_EXPORT_WIBU_IXAP)
#if defined(_MSC_VER) && (_MSC_VER > 0)
#define WupiApiEntry
#elif defined(__GNUC__) && (__GNUC__ >= 4)
#define WupiApiEntry __attribute__((visibility("default")))
#else
#define WupiApiEntry
#endif
#else
#define WupiApiEntry
#endif

/* use default license */
#define WupiDefaultLicenseId 0

#define WupiNoLicenseId -1

/* open & close a license */
WupiApiEntry int WupiCall WupiAllocateLicenseId(int iLicenseList);
WupiApiEntry int WupiCall WupiFreeLicenseId(int iLicenseList);

/* returns the native handle of the license */
WupiApiEntry int WupiCall WupiGetHandleId(int iLicenseList);

/* returns the license type */
WupiApiEntry int WupiCall WupiGetLicenseTypeId(int iLicenseList);

/* returns information from the license */
#define WupiQIUnitCounter 0
#define WupiQIExpTime 1
#define WupiQIActTime 2
#define WupiQIFeatureMap 3
#define WupiQIBoxMask 4
#define WupiQIBoxSerial 5
#define WupiQIFirmCode 6
#define WupiQIProductCode 7
#define WupiQIUsagePeriod 8
#define WupiQICopyProtectionSystem 9
#define WupiQIMappedLastError 10
#define WupiQIMaintenancePeriodStart 11
#define WupiQIMaintenancePeriodEnd 12
#define WupiQIFeatureCode 13
#define WupiQIReleaseDate 14
#define WupiQICmdMask 15

WupiApiEntry int WupiCall WupiQueryInfoId(int iLicenseList, int iCmd);

/* returns the current set error code */
WupiApiEntry int WupiCall WupiGetLastError();

/* define for name unification */
#define WupiGetLastErrorId WupiGetLastError

/* license check */
WupiApiEntry int WupiCall WupiCheckLicenseId(int iLicenseList);
WupiApiEntry int WupiCall WupiCheckLicenseQuickId(int iLicenseList);

/* encrypt & decrypt functions */
WupiApiEntry int WupiCall WupiEncryptCodeId(int iFunction);
WupiApiEntry int WupiCall WupiDecryptCodeId(int iFunction);

/* miscellaneous functions */
WupiApiEntry int WupiCall WupiCheckDebuggerId(int iLicenseList, int nLevel);
WupiApiEntry int WupiCall WupiDecreaseUnitCounterId(int iLicenseList, int cUnits);

/* read/write data functions */

/* special functions */

WupiApiEntry int WupiCall WupiExecuteMovedCodeId(int functionId, int stateId, const void* input,
                                                 void* output);

WupiApiEntry int WupiCall WupiDecryptCodeId2(int functionId, int stateId);

/* returns information from the license */
#define WupiRDError 0x80000000
#define WupiRDMoreDataAvail 0x40000000

WupiApiEntry int WupiCall WupiReadDataIntegerId(int iLicenseList, int iOffset);
WupiApiEntry int WupiCall WupiReadDataId(int iLicenseList, int iOffset, void* pvData,
                                         unsigned int cbData);

WupiApiEntry int WupiCall WupiWriteDataIntegerId(int iLicenseList, int iOffset, int iData);
WupiApiEntry int WupiCall WupiWriteDataId(int iLicenseList, int iOffset, void* pvData, int cbData);

#if !defined(_NO_INDEX_CONVERTION_WIBU_IXAP)

#define WupiAllocateLicense WupiAllocateLicenseId
#define WupiFreeLicense WupiFreeLicenseId
#define WupiGetHandle WupiGetHandleId
#define WupiGetLicenseType WupiGetLicenseTypeId
#define WupiQueryInfo WupiQueryInfoId
#define WupiCheckLicense WupiCheckLicenseId
#define WupiCheckLicenseQuick WupiCheckLicenseQuickId
#define WupiEncryptCode WupiEncryptCodeId
#define WupiDecryptCode WupiDecryptCodeId
#define WupiCheckDebugger WupiCheckDebuggerId
#define WupiDecreaseUnitCounter WupiDecreaseUnitCounterId
#define WupiReadDataInteger WupiReadDataIntegerId
#define WupiReadData WupiReadDataId
#define WupiWriteDataInteger WupiWriteDataIntegerId
#define WupiWriteData WupiWriteDataId

#endif

#if defined(__linux__)

#ifndef EXTERN_C
#ifdef __cplusplus
#define EXTERN_C extern "C"
#else
#define EXTERN_C
#endif
#endif

#define WIBU_PHDR_GAP \
  EXTERN_C __attribute__((section(".text#"), aligned(0x10), visibility("default"), used)) \
  const unsigned char _phdr_rxfpmuiorgtc54re4398[0x1000] = \
    {      0x57, 0x49, 0x42, 0x55, 0x50, 0x48, 0x44, 0x52, \
           0x3b, 0x89, 0x78, 0xf5, 0xbc, 0xdd, 0x53, 0x66, \
           0x6d, 0x86, 0x02, 0x70, 0xe1, 0xa8, 0x85, 0x6c, \
           0x00, 0x10, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00  \
    };

#else
#define WIBU_PHDR_GAP
#endif

#if defined(__cplusplus)
} // extern "C"
#endif

#endif /* !defined(_INC_WIBU_IXAP) */
