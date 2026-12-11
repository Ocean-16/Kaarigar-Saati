module.exports = {
  expo: {
    name: "Kaarigar Saathi",
    slug: "kaarigar-saathi",
    version: "0.1.0",
    android: { package: "in.kaarigarsaathi.mobile" },
    ios: { bundleIdentifier: "in.kaarigarsaathi.mobile" },
    plugins: [
      ["expo-camera", { cameraPermission: "Take a product photo for your listing.", recordAudioAndroid: false }],
      ["expo-speech-recognition", { microphonePermission: "Dictate after confirmation.", speechRecognitionPermission: "Use on-device dictation when selected." }],
      ["expo-audio", { microphonePermission: "Record one voice request after you confirm." }],
      ["expo-build-properties", { android: { usesCleartextTraffic: process.env.KAARIGAR_LOCAL_HTTP === "1" } }]
    ]
  }
};
