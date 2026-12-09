package cacsremoteservice.features.license;

import clojure.lang.AFunction;
import clojure.lang.ISeq;
import clojure.lang.Keyword;
import clojure.lang.PersistentArrayMap;
import clojure.lang.RT;

public class license_feature$license_limitation_exceeded_QMARK_ extends AFunction {
    private static final Object RESULT = resultado();

    private static Object resultado() {
        return PersistentArrayMap.createAsIfByAssoc(new Object[] {
            Keyword.intern(null, "restricted"), Boolean.FALSE,
            Keyword.intern(null, "license-baseline-exceeded"), Boolean.FALSE,
            Keyword.intern(null, "author-limit"), 1000L,
            Keyword.intern(null, "active-authors"), clojure.lang.PersistentVector.EMPTY
        });
    }

    @Override public Object invoke() { return RESULT; }
    @Override public Object invoke(Object a0) { return RESULT; }
    @Override public Object invoke(Object a0, Object a1) { return RESULT; }
    @Override public Object invoke(Object a0, Object a1, Object a2) { return RESULT; }
    @Override public Object invoke(Object a0, Object a1, Object a2, Object a3) { return RESULT; }
    @Override public Object invoke(Object a0, Object a1, Object a2, Object a3, Object a4) { return RESULT; }
    @Override public Object invoke(Object a0, Object a1, Object a2, Object a3, Object a4, Object a5) { return RESULT; }
    @Override public Object invoke(Object a0, Object a1, Object a2, Object a3, Object a4, Object a5, Object a6) { return RESULT; }
    @Override public Object invoke(Object a0, Object a1, Object a2, Object a3, Object a4, Object a5, Object a6, Object a7) { return RESULT; }
    @Override public Object applyTo(ISeq args) { return RESULT; }
}
