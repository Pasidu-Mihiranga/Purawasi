import i18n from "i18next";
import { initReactI18next } from "react-i18next";

const resources = {
  en: {
    translation: {
      app_name: "Purawasi",
      tagline: "Government services, made simple.",
      ask_placeholder: "Ask about passports, NIC, certificates…",
      send: "Send",
      thinking: "Thinking…",
      welcome_title: "How can I help you today?",
      welcome_sub: "Ask in Sinhala, Tamil, or English — by text or voice.",
    },
  },
  si: {
    translation: {
      app_name: "පුරවැසි",
      tagline: "රාජ්‍ය සේවා, සරලව.",
      ask_placeholder: "ගමන් බලපත්‍ර, හැඳුනුම්පත්, සහතික ගැන අසන්න…",
      send: "යවන්න",
      thinking: "සිතමින්…",
      welcome_title: "අද මට ඔබට කෙසේ උදව් කළ හැකිද?",
      welcome_sub: "සිංහල, දෙමළ හෝ ඉංග්‍රීසි බසින් අසන්න — පෙළින් හෝ හඬින්.",
    },
  },
  ta: {
    translation: {
      app_name: "புரவசி",
      tagline: "அரசு சேவைகள், எளிமையாக்கப்பட்டது.",
      ask_placeholder: "கடவுச்சீட்டு, அடையாள அட்டை, சான்றிதழ்கள் பற்றி கேளுங்கள்…",
      send: "அனுப்பு",
      thinking: "சிந்திக்கிறது…",
      welcome_title: "இன்று நான் உங்களுக்கு எப்படி உதவ முடியும்?",
      welcome_sub: "சிங்களம், தமிழ் அல்லது ஆங்கிலத்தில் கேளுங்கள் — உரை அல்லது குரல் மூலம்.",
    },
  },
};

i18n.use(initReactI18next).init({
  resources,
  lng: localStorage.getItem("purawasi_lang") ?? "en",
  fallbackLng: "en",
  interpolation: { escapeValue: false },
});

export default i18n;
