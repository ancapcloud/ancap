import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  AppState,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import {
  heartbeatPhoneNode,
  joinThisPhone,
  loadPhoneSession,
  loadStoredPhoneNode,
  loginPhoneOwner,
  phonePlatformFromOs,
  readPhoneConsent,
  readPhoneOwner,
  recordPhoneConsent,
  setPhonePaused,
  PHONE_HEARTBEAT_MS,
  type StoredPhoneNode,
} from "@/lib/phone-node";

import { classifyText, localStats, textModes } from "@/lib/local-text";

function LocalText() {
  const { i18n } = useTranslation();
  const ru = i18n.language.startsWith("ru");
  const [mode, setMode] = useState<keyof typeof textModes>("Eco");
  const [input, setInput] = useState("");
  const stats = localStats(input, mode);
  const tags = classifyText(input,mode).map(key=>ru?{invoice:"Оплата",meeting:"Встреча",support:"Поддержка"}[key]:key);
  return <View>
    <Text style={styles.meta}>{ru ? "Локальный подсчёт слов. Без отправки текста и выплат." : "Local word count. No upload or rewards."}</Text>
    {(["Eco", "Balanced", "Maximum"] as const).map(key =>
      <Pressable key={key} accessibilityRole="radio" accessibilityState={{checked:key===mode}}
        onPress={()=>setMode(key)} style={styles.button}>
        <Text style={styles.buttonText}>{mode===key?"✓ ":""}{key} · {textModes[key]}</Text>
      </Pressable>)}
    <TextInput style={styles.input} multiline value={input} onChangeText={setInput}
      maxLength={20000} autoCorrect={false} accessibilityLabel={ru?"Текст":"Text"} />
    {tags.length>0&&<Text style={styles.meta}>{ru?"Темы по ключевым словам":"Keyword topics"} · {tags.join(", ")}</Text>}
    <Text style={styles.meta}>{ru?"Слов":"Words"} {stats.words} · {ru?"Уникальных":"Unique"} {stats.unique}
      {stats.truncated ? (ru?" · Учтена только часть текста":" · Partial text") : ""}</Text>
  </View>;
}

export default function PhoneNodeScreen() {
  const { t } = useTranslation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [session, setSession] = useState<string | null>(null);
  const [consent, setConsent] = useState(false);
  const [clauses, setClauses] = useState({
    unified_system: false,
    spare_capacity: false,
    acp_completed_work: false,
    checked_model_classes: false,
    pause_and_ceiling: false,
    reassembly_opted_in: false,
  });
  const [modelDownload, setModelDownload] = useState(false);
  const [node, setNode] = useState<StoredPhoneNode | null>(null);
  const [paused, setPaused] = useState(false);
  const [online, setOnline] = useState(false);
  const [earned, setEarned] = useState("0.00");
  const [error, setError] = useState("");
  const platform = phonePlatformFromOs();

  const refresh = useCallback(async (token: string, stored: StoredPhoneNode | null) => {
    const owner = await readPhoneOwner(token);
    const current = owner?.nodes?.find((row: { id: string }) => row.id === stored?.id) || owner?.nodes?.[0];
    setConsent(Boolean(owner?.consent_accepted));
    setPaused(Boolean(current?.paused));
    setOnline(Boolean(current?.online));
    setEarned(Number(current?.earned_acp ?? 0).toFixed(2));
  }, []);

  useEffect(() => {
    void (async () => {
      const saved = await loadPhoneSession();
      const stored = await loadStoredPhoneNode();
      setSession(saved);
      setNode(stored);
      if (saved) {
        try {
          const status = await readPhoneConsent(saved);
          setConsent(Boolean(status?.accepted));
          await refresh(saved, stored);
        } catch (err) {
          setError(err instanceof Error ? err.message : t("phoneNode.loadFailed"));
        }
      }
    })();
  }, [refresh, t]);

  useEffect(() => {
    if (!node) return;
    let cancelled = false;
    const beat = async () => {
      if (cancelled || AppState.currentState !== "active") return;
      try {
        await heartbeatPhoneNode(node);
        if (session) await refresh(session, node);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : t("phoneNode.heartbeatFailed"));
      }
    };
    void beat();
    const timer = setInterval(() => void beat(), PHONE_HEARTBEAT_MS);
    const sub = AppState.addEventListener("change", (state) => {
      if (state === "active") void beat();
    });
    return () => {
      cancelled = true;
      clearInterval(timer);
      sub.remove();
    };
  }, [node, refresh, session, t]);

  const onLogin = async () => {
    setError("");
    try {
      const token = await loginPhoneOwner(email.trim(), password);
      setSession(token);
      setPassword("");
      const status = await readPhoneConsent(token);
      setConsent(Boolean(status?.accepted));
      await refresh(token, node);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("phoneNode.signInFailed"));
    }
  };

  const onConsent = async () => {
    if (!session) return;
    setError("");
    try {
      await recordPhoneConsent(session, modelDownload);
      setConsent(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("phoneNode.consentFailed"));
    }
  };

  const onJoin = async () => {
    if (!session || !platform || !consent) return;
    setError("");
    try {
      const stored = await joinThisPhone(session, platform);
      setNode(stored);
      await heartbeatPhoneNode(stored);
      await refresh(session, stored);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("phoneNode.joinFailed"));
    }
  };

  const onPause = async () => {
    if (!session || !node) return;
    setError("");
    try {
      await setPhonePaused(session, node.id, !paused);
      await refresh(session, node);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("phoneNode.pauseFailed"));
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.title}>{t("phoneNode.title")}</Text>
      <Text style={styles.meta}>{t("phoneNode.lead")}</Text>
      <Text style={styles.meta}>{t("phoneNode.noGuarantee")}</Text>
      <Text style={styles.meta}>{t("phoneNode.noLocalModel")}</Text>
      <Text style={styles.meta}>{t("phoneNode.keepOpen")}</Text>
      <Text style={styles.meta}>{t("phoneNode.filesSafe")}</Text>
      <Text style={styles.meta}>{t("phoneNode.tokenHidden")}</Text>

      {!session ? (
        <View style={styles.card}>
          <Text style={styles.label}>{t("phoneNode.signIn")}</Text>
          <TextInput
            autoCapitalize="none"
            keyboardType="email-address"
            placeholder={t("phoneNode.email")}
            placeholderTextColor="#64748b"
            style={styles.input}
            value={email}
            onChangeText={setEmail}
          />
          <TextInput
            secureTextEntry
            placeholder={t("phoneNode.password")}
            placeholderTextColor="#64748b"
            style={styles.input}
            value={password}
            onChangeText={setPassword}
          />
          <Pressable style={styles.button} onPress={() => void onLogin()}>
            <Text style={styles.buttonText}>{t("phoneNode.signIn")}</Text>
          </Pressable>
          <Text style={styles.meta}>{t("phoneNode.turnstileHint")}</Text>
        </View>
      ) : (
        <View style={styles.card}>
          <Text style={styles.meta}>{consent ? t("phoneNode.consentRecorded") : t("phoneNode.consentNeeded")}</Text>
          {!consent ? (
            <>
              {(
                [
                  "unified_system",
                  "spare_capacity",
                  "acp_completed_work",
                  "checked_model_classes",
                  "pause_and_ceiling",
                  "reassembly_opted_in",
                ] as const
              ).map((clause) => (
                <Pressable
                  key={clause}
                  onPress={() =>
                    setClauses((current) => ({ ...current, [clause]: !current[clause] }))
                  }
                >
                  <Text style={styles.meta}>
                    {clauses[clause] ? "☑ " : "☐ "}
                    {t(`phoneNode.clauses.${clause}`)}
                  </Text>
                </Pressable>
              ))}
              <Pressable
                accessibilityRole="checkbox"
                accessibilityState={{ checked: modelDownload }}
                onPress={() => setModelDownload((current) => !current)}
              >
                <Text style={styles.meta}>
                  {modelDownload ? "☑ " : "☐ "}
                  {t("phoneNode.modelDownload")}
                </Text>
              </Pressable>
              <Pressable
                style={[
                  styles.button,
                  !Object.values(clauses).every(Boolean) ? styles.buttonDisabled : null,
                ]}
                disabled={!Object.values(clauses).every(Boolean)}
                onPress={() => void onConsent()}
              >
                <Text style={styles.buttonText}>{t("phoneNode.recordConsent")}</Text>
              </Pressable>
            </>
          ) : null}
          {platform ? (
            <Pressable
              style={[styles.button, !consent || node ? styles.buttonDisabled : null]}
              disabled={!consent || Boolean(node)}
              onPress={() => void onJoin()}
            >
              <Text style={styles.buttonText}>{node ? t("phoneNode.joined") : t("phoneNode.join")}</Text>
            </Pressable>
          ) : (
            <Text style={styles.meta}>{t("phoneNode.needPhone")}</Text>
          )}
          {node ? (
            <>
              <Text style={styles.meta}>
                {paused ? t("phoneNode.paused") : online ? t("phoneNode.online") : t("phoneNode.offline")}
              </Text>
              {consent && !paused && <LocalText />}
              <Text style={styles.meta}>{t("phoneNode.recorded")}: {earned} ACP</Text>
              <Pressable style={styles.button} onPress={() => void onPause()}>
                <Text style={styles.buttonText}>{paused ? t("phoneNode.resume") : t("phoneNode.pause")}</Text>
              </Pressable>
            </>
          ) : null}
        </View>
      )}
      {error ? <Text style={styles.error}>{error}</Text> : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: 16, gap: 10 },
  title: { color: "#f5f7ff", fontSize: 22, fontWeight: "700" },
  meta: { color: "#94a3b8", fontSize: 14, lineHeight: 20 },
  card: {
    backgroundColor: "#111827",
    borderRadius: 12,
    padding: 16,
    gap: 10,
    borderColor: "#1e293b",
    borderWidth: 1,
  },
  label: { color: "#f5f7ff", fontWeight: "600" },
  input: {
    borderColor: "#334155",
    borderWidth: 1,
    borderRadius: 10,
    color: "#f5f7ff",
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  button: {
    backgroundColor: "#10b981",
    borderRadius: 10,
    paddingVertical: 12,
    alignItems: "center",
  },
  buttonDisabled: { opacity: 0.5 },
  buttonText: { color: "#042f1a", fontWeight: "700" },
  error: { color: "#fca5a5" },
});
