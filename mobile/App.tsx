import { useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { StatusBar } from "expo-status-bar";
import { sendChat } from "./src/api";
import { theme } from "./src/theme";

interface Msg {
  role: "user" | "assistant";
  content: string;
}

export default function App() {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);

  async function send() {
    const text = input.trim();
    if (!text || busy) return;
    setInput("");
    setBusy(true);
    setMessages((m) => [...m, { role: "user", content: text }, { role: "assistant", content: "" }]);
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
  }

  return (
    <View style={styles.screen}>
      <StatusBar style="dark" />
      <View style={styles.header}>
        <Text style={styles.title}>Purawasi</Text>
        <Text style={styles.tagline}>Government services, made simple.</Text>
      </View>

      <FlatList
        style={styles.list}
        data={messages}
        keyExtractor={(_, i) => String(i)}
        renderItem={({ item }) => (
          <View style={[styles.bubble, item.role === "user" ? styles.user : styles.assistant]}>
            <Text style={item.role === "user" ? styles.userText : styles.assistantText}>
              {item.content || "…"}
            </Text>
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
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: theme.colors.base, paddingTop: 60, paddingHorizontal: 16 },
  header: { marginBottom: 16 },
  title: { fontSize: 32, fontWeight: "800", color: theme.colors.foreground },
  tagline: { color: theme.colors.muted },
  list: { flex: 1 },
  bubble: { padding: 14, borderRadius: 24, marginVertical: 6, maxWidth: "85%" },
  user: { backgroundColor: theme.colors.accent, alignSelf: "flex-end" },
  assistant: { backgroundColor: theme.colors.base, alignSelf: "flex-start", elevation: 3 },
  userText: { color: "#fff" },
  assistantText: { color: theme.colors.foreground },
  inputRow: { flexDirection: "row", alignItems: "center", gap: 10, paddingVertical: 12 },
  input: {
    flex: 1,
    backgroundColor: theme.colors.base,
    borderRadius: 16,
    paddingHorizontal: 16,
    paddingVertical: 12,
    color: theme.colors.foreground,
    elevation: 2,
  },
  sendBtn: {
    backgroundColor: theme.colors.accent,
    borderRadius: 16,
    paddingHorizontal: 20,
    paddingVertical: 14,
  },
  sendText: { color: "#fff", fontWeight: "600" },
});
