import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { StatusBar } from "expo-status-bar";
import {
  ActionCenter,
  Checklist,
  clearAuthenticatedSession,
  completeTask,
  getActionCenter,
  getChecklist,
  sendChat,
} from "./src/api";
import { useKeycloakAuth } from "./src/keycloak";
import { theme } from "./src/theme";

interface Msg {
  role: "user" | "assistant";
  content: string;
}

type Surface = "chat" | "services" | "actions";

const services = [
  { id: "passport", label: "Passport" },
  { id: "nic", label: "National ID" },
  { id: "birth_certificate", label: "Birth certificate" },
];

export default function App() {
  const [surface, setSurface] = useState<Surface>("chat");
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [selectedService, setSelectedService] = useState(services[0].id);
  const [checklist, setChecklist] = useState<Checklist | null>(null);
  const [actions, setActions] = useState<ActionCenter | null>(null);
  const [loadingPanel, setLoadingPanel] = useState(false);
  const [panelError, setPanelError] = useState<string | null>(null);
  const auth = useKeycloakAuth();

  useEffect(() => {
    if (surface === "services") {
      setLoadingPanel(true);
      setPanelError(null);
      getChecklist(selectedService)
        .then(setChecklist)
        .catch((error: Error) => setPanelError(error.message))
        .finally(() => setLoadingPanel(false));
    }
  }, [selectedService, surface]);

  useEffect(() => {
    if (surface !== "actions") return;
    setLoadingPanel(true);
    setPanelError(null);
    getActionCenter()
      .then(setActions)
      .catch((error: Error) => setPanelError(error.message))
      .finally(() => setLoadingPanel(false));
  }, [surface]);

  async function send() {
    const text = input.trim();
    if (!text || busy) return;
    setInput("");
    setBusy(true);
    setMessages((m) => [...m, { role: "user", content: text }, { role: "assistant", content: "" }]);
    try {
      await sendChat(text, "auto", {
        onToken: (tok) =>
          setMessages((m) => {
            const copy = [...m];
            copy[copy.length - 1] = {
              ...copy[copy.length - 1],
              content: copy[copy.length - 1].content + tok,
            };
            return copy;
          }),
        onDone: () => setBusy(false),
      });
    } catch (error) {
      setMessages((m) => {
        const copy = [...m];
        copy[copy.length - 1] = {
          ...copy[copy.length - 1],
          content: error instanceof Error ? error.message : "Unable to reach Purawasi.",
        };
        return copy;
      });
      setBusy(false);
    }
  }

  async function markComplete(taskId: string) {
    try {
      await completeTask(taskId);
      setActions((current) =>
        current
          ? {
              ...current,
              tasks: current.tasks.map((task) => task.id === taskId ? { ...task, status: "completed" } : task),
              next_actions: current.next_actions.filter((task) => task.id !== taskId),
              open_task_count: Math.max(0, current.open_task_count - 1),
            }
          : current,
      );
    } catch (error) {
      setPanelError(error instanceof Error ? error.message : "Unable to update this task.");
    }
  }

  return (
    <View style={styles.screen}>
      <StatusBar style="dark" />
      <View style={styles.header}>
        <View>
          <Text style={styles.title}>Purawasi</Text>
          <Text style={styles.tagline}>Government services, made simple.</Text>
        </View>
        <Pressable
          style={styles.authBtn}
          disabled={!auth.ready}
          onPress={() => {
            if (auth.signedIn) clearAuthenticatedSession();
            else auth.signIn();
          }}
          accessibilityLabel={auth.signedIn ? "Sign out" : "Sign in with Keycloak"}
        >
          <Text style={styles.sendText}>{auth.signedIn ? "Sign out" : "Sign in"}</Text>
        </Pressable>
      </View>

      <View style={styles.tabs}>
        {(["chat", "services", "actions"] as Surface[]).map((item) => (
          <Pressable key={item} style={[styles.tab, surface === item && styles.activeTab]} onPress={() => setSurface(item)}>
            <Text style={[styles.tabText, surface === item && styles.activeTabText]}>
              {item === "chat" ? "Chat" : item === "services" ? "Services" : "My actions"}
            </Text>
          </Pressable>
        ))}
      </View>

      {surface === "chat" && (
        <>
          <FlatList
            style={styles.list}
            data={messages}
            keyExtractor={(_, i) => String(i)}
            ListEmptyComponent={<Text style={styles.empty}>Ask anything about a government service to get a guided next step.</Text>}
            renderItem={({ item }) => (
              <View style={[styles.bubble, item.role === "user" ? styles.user : styles.assistant]}>
                <Text style={item.role === "user" ? styles.userText : styles.assistantText}>{item.content || "…"}</Text>
              </View>
            )}
          />
          <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined}>
            <View style={styles.inputRow}>
              <TextInput
                style={styles.input}
                value={input}
                onChangeText={setInput}
                placeholder="Ask about passports, NIC, certificates…"
                placeholderTextColor={theme.colors.placeholder}
                onSubmitEditing={send}
              />
              <Pressable style={styles.sendBtn} onPress={send} disabled={busy}>
                {busy ? <ActivityIndicator color="#fff" /> : <Text style={styles.sendText}>Send</Text>}
              </Pressable>
            </View>
          </KeyboardAvoidingView>
        </>
      )}

      {surface === "services" && (
        <ScrollView style={styles.panel} contentContainerStyle={styles.panelContent}>
          <Text style={styles.panelTitle}>Service checklist</Text>
          <Text style={styles.panelHint}>Choose a service to see the documents and steps a citizen needs.</Text>
          <View style={styles.serviceRow}>
            {services.map((service) => (
              <Pressable key={service.id} style={[styles.serviceChip, selectedService === service.id && styles.selectedChip]} onPress={() => setSelectedService(service.id)}>
                <Text style={selectedService === service.id ? styles.selectedChipText : styles.chipText}>{service.label}</Text>
              </Pressable>
            ))}
          </View>
          {loadingPanel && <ActivityIndicator color={theme.colors.accent} />}
          {panelError && <Text style={styles.error}>{panelError}</Text>}
          {checklist?.items.map((item, index) => (
            <View style={styles.checkItem} key={`${item.label}-${index}`}>
              <Text style={styles.checkMark}>{item.required === false ? "○" : "✓"}</Text>
              <View style={styles.checkCopy}>
                <Text style={styles.checkLabel}>{item.label}</Text>
                {!!item.description && <Text style={styles.checkDescription}>{item.description}</Text>}
              </View>
            </View>
          ))}
        </ScrollView>
      )}

      {surface === "actions" && (
        <ScrollView style={styles.panel} contentContainerStyle={styles.panelContent}>
          <Text style={styles.panelTitle}>My action center</Text>
          <Text style={styles.panelHint}>Tasks and notifications stay connected to your citizen profile.</Text>
          {loadingPanel && <ActivityIndicator color={theme.colors.accent} />}
          {panelError && <Text style={styles.error}>{panelError}</Text>}
          {!!actions && <Text style={styles.count}>{actions.open_task_count} open task{actions.open_task_count === 1 ? "" : "s"}</Text>}
          {actions?.tasks.map((task) => (
            <View style={styles.task} key={String(task.id)}>
              <View style={styles.checkCopy}>
                <Text style={styles.checkLabel}>{String(task.title ?? "Task")}</Text>
                <Text style={styles.checkDescription}>{String(task.status ?? "open")} {task.service ? `· ${String(task.service)}` : ""}</Text>
              </View>
              {task.status === "open" && <Pressable style={styles.smallButton} onPress={() => markComplete(String(task.id))}><Text style={styles.sendText}>Done</Text></Pressable>}
            </View>
          ))}
          {!!actions && actions.tasks.length === 0 && <Text style={styles.empty}>Your action list is clear. Ask Purawasi about a service to get started.</Text>}
          {!!actions && actions.unread_notifications.length > 0 && <Text style={styles.notice}>{actions.unread_notifications.length} unread notification{actions.unread_notifications.length === 1 ? "" : "s"}</Text>}
        </ScrollView>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: theme.colors.base, paddingTop: 60, paddingHorizontal: 16 },
  header: { marginBottom: 14, flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start" },
  title: { fontSize: 32, fontWeight: "800", color: theme.colors.foreground },
  tagline: { color: theme.colors.muted },
  tabs: { flexDirection: "row", gap: 8, marginBottom: 12 },
  tab: { flex: 1, paddingVertical: 10, borderRadius: 14, alignItems: "center" },
  activeTab: { backgroundColor: theme.colors.accent },
  tabText: { color: theme.colors.muted, fontWeight: "600" },
  activeTabText: { color: "#fff" },
  list: { flex: 1 },
  panel: { flex: 1 },
  panelContent: { paddingBottom: 28 },
  panelTitle: { fontSize: 24, fontWeight: "800", color: theme.colors.foreground, marginBottom: 6 },
  panelHint: { color: theme.colors.muted, marginBottom: 16, lineHeight: 20 },
  serviceRow: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 16 },
  serviceChip: { borderRadius: 14, paddingHorizontal: 12, paddingVertical: 9, backgroundColor: theme.colors.base, elevation: 2 },
  selectedChip: { backgroundColor: theme.colors.accent },
  chipText: { color: theme.colors.foreground },
  selectedChipText: { color: "#fff", fontWeight: "700" },
  checkItem: { flexDirection: "row", alignItems: "flex-start", backgroundColor: theme.colors.base, padding: 14, borderRadius: 16, marginBottom: 10, elevation: 2 },
  checkMark: { color: theme.colors.accent, fontSize: 20, fontWeight: "800", marginRight: 10 },
  checkCopy: { flex: 1 },
  checkLabel: { color: theme.colors.foreground, fontWeight: "700" },
  checkDescription: { color: theme.colors.muted, marginTop: 4, lineHeight: 18 },
  task: { flexDirection: "row", alignItems: "center", backgroundColor: theme.colors.base, padding: 14, borderRadius: 16, marginBottom: 10, elevation: 2 },
  count: { color: theme.colors.accent, fontWeight: "800", marginBottom: 10 },
  smallButton: { backgroundColor: theme.colors.accent, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 9 },
  notice: { color: theme.colors.accentSecondary, fontWeight: "700", marginTop: 8 },
  empty: { color: theme.colors.muted, textAlign: "center", paddingVertical: 28, lineHeight: 21 },
  error: { color: "#b42318", marginBottom: 12 },
  bubble: { padding: 14, borderRadius: 24, marginVertical: 6, maxWidth: "85%" },
  user: { backgroundColor: theme.colors.accent, alignSelf: "flex-end" },
  assistant: { backgroundColor: theme.colors.base, alignSelf: "flex-start", elevation: 3 },
  userText: { color: "#fff" },
  assistantText: { color: theme.colors.foreground },
  inputRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 12 },
  input: { flex: 1, backgroundColor: theme.colors.base, borderRadius: 16, paddingHorizontal: 16, paddingVertical: 12, color: theme.colors.foreground, elevation: 2 },
  sendBtn: { backgroundColor: theme.colors.accent, borderRadius: 16, paddingHorizontal: 20, paddingVertical: 14 },
  authBtn: { backgroundColor: theme.colors.accent, borderRadius: 16, paddingHorizontal: 16, paddingVertical: 10 },
  sendText: { color: "#fff", fontWeight: "600" },
});
