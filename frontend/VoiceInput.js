import React, { useEffect, useRef, useState } from 'react';
import { AppState, Button, Linking, Modal, Pressable, ScrollView, Switch, Text, TextInput, View } from 'react-native';
import { AudioModule, RecordingPresets, setAudioModeAsync, useAudioRecorder } from 'expo-audio';
import { File } from 'expo-file-system';
import { ExpoSpeechRecognitionModule as Speech, useSpeechRecognitionEvent } from 'expo-speech-recognition';
import { api } from './api';

const languages = { en: 'English', te: 'తెలుగు', hi: 'हिन्दी', as: 'অসমীয়া (draft)', mwr: 'मारवाड़ी (experimental)' };

export function VoiceInput({ target, language, setLanguage, onResult, onClose, t }) {
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const [phase, setPhase] = useState('ready');
  const [typed, setTyped] = useState('');
  const [mixedSpeech, setMixedSpeech] = useState(false);
  const [reviewPrompt, setReviewPrompt] = useState('');
  const [transcriptLanguage, setTranscriptLanguage] = useState(language);
  const [error, setError] = useState('');
  const [needsSettings, setNeedsSettings] = useState(false);
  const active = useRef(true);
  const locked = useRef(false);
  const timer = useRef(null);
  const recording = useRef(false);
  const fileUri = useRef(null);
  const deviceListening = useRef(false);
  const requestingPermission = useRef(false);
  useSpeechRecognitionEvent('result', event => {
    if (active.current && deviceListening.current && event.isFinal) setTyped(event.results[0]?.transcript || '');
  });
  useSpeechRecognitionEvent('end', () => {
    if (active.current && deviceListening.current) {deviceListening.current=false;setPhase('ready');}
  });
  useSpeechRecognitionEvent('error', () => {
    if (active.current && deviceListening.current) {
      deviceListening.current=false;setError('Offline dictation unavailable for this language. Type or record a clip.');setPhase('ready');
    }
  });
  async function dictateOffline() {
    if (!Speech.supportsOnDeviceRecognition()) throw Error('Offline dictation unavailable on this phone.');
    setPhase('starting');
    if (!(await requestMicrophone(() => Speech.requestPermissionsAsync()))) return;
    const locales={en:'en-IN',hi:'hi-IN',te:'te-IN',as:'as-IN',mwr:'mwr-IN'};
    deviceListening.current = true;
    try {
      Speech.start({lang:locales[language],requiresOnDeviceRecognition:true,interimResults:false,recordingOptions:{persist:false}});
      setPhase('dictating');
    } catch (error) {
      deviceListening.current = false;
      throw error;
    }
  }
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  function erase() {
    const uri = fileUri.current || recorder.uri;
    if (uri) {
      const file = new File(uri);
      if (file.exists) file.delete();
    }
    fileUri.current = null;
  }
  async function discard() {
    active.current = false;
    clearTimeout(timer.current);
    if (deviceListening.current) {deviceListening.current=false;Speech.abort();}
    try {
      if (recording.current) await recorder.stop();
    } finally {
      recording.current = false;
      try { erase(); } finally { await setAudioModeAsync({ allowsRecording: false }); }
    }
  }
  async function close() {
    try { await discard(); } finally { closeRef.current(); }
  }
  useEffect(() => {
    active.current = true;
    const sub = AppState.addEventListener('change', state => {
      // Android can switch activities while showing its microphone permission dialog.
      // There is no active recording during that dialog.
      if (state === 'background' && active.current && !requestingPermission.current) close().catch(()=>{});
    });
    return () => { sub.remove(); if (active.current) discard().catch(()=>{}); };
  }, [recorder]);

  async function attempt(fn) {
    if (locked.current || !active.current) return;
    locked.current = true;
    setError('');
    setNeedsSettings(false);
    try { await fn(); }
    catch (e) {
      if (active.current) {
        setError(e?.message || t('Voice input failed. Please try again.', 'వాయిస్ ఇన్‌పుట్ పని చేయలేదు. మళ్లీ ప్రయత్నించండి.'));
        setPhase(previous => previous === 'transcript' ? previous : fileUri.current ? 'review' : 'ready');
      }
    }
    finally { locked.current = false; }
  }

  async function requestMicrophone(request) {
    requestingPermission.current = true;
    try {
      const permission = await request();
      if (!active.current) return false;
      if (!permission.granted) {
        setNeedsSettings(permission.canAskAgain === false);
        throw Error(t('Allow microphone access or type your words.', 'మైక్ అనుమతి ఇవ్వండి లేదా టైప్ చేయండి.'));
      }
      if (AppState.currentState === 'background') {
        throw Error(t('Return to the app and tap record again.', 'యాప్‌కి తిరిగి వచ్చి రికార్డ్ బటన్ మళ్లీ నొక్కండి.'));
      }
      return true;
    } finally {
      requestingPermission.current = false;
    }
  }
  async function finish() {
    if (!active.current || !recording.current) return;
    recording.current = false;
    clearTimeout(timer.current);
    await recorder.stop();
    if (!active.current) return;
    fileUri.current = recorder.uri;
    await setAudioModeAsync({ allowsRecording: false });
    if (!fileUri.current) throw Error('No recording available. Please retry.');
    setPhase('review');
  }
  async function start() {
    setPhase('starting');
    if (!(await requestMicrophone(() => AudioModule.requestRecordingPermissionsAsync()))) return;
    await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
    await recorder.prepareToRecordAsync();
    if (!active.current) { await recorder.stop(); erase(); return; }
    recorder.record();
    recording.current = true;
    setPhase('recording');
    timer.current = setTimeout(() => attempt(finish), 30000);
  }
  async function deliver(text, spokenLanguage = language) {
    await onResult(text, spokenLanguage, () => active.current);
    if (active.current) await close();
  }
  async function send() {
    setPhase('sending');
    const mixed = mixedSpeech && (language === 'en' || language === 'hi');
    const path = '/voice/transcribe?language=' + language + (mixed ? '&mixed_language=true' : '');
    const data = await api(path, new File(fileUri.current), 'audio/mp4');
    if (!active.current) return;
    setTyped(target === 'command' ? data.original : data.normalized);
    setReviewPrompt(data.review_prompt || '');
    setTranscriptLanguage(data.command_language || language);
    erase();
    setPhase('transcript');
  }
  return <Modal visible animationType="slide" onRequestClose={()=>close().catch(()=>{})}>
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{padding:28,gap:16}}>
      <Text accessibilityRole="header" style={{fontSize:26}}>{t('Voice input','వాయిస్ ఇన్‌పుట్')}</Text>
      {!!error && <Text accessibilityRole="alert">{error}</Text>}
      {needsSettings && <Button title={t('Open microphone settings','మైక్ సెట్టింగులు తెరవండి')}
        onPress={()=>Linking.openSettings().catch(()=>setError(t('Open Settings to allow the microphone.','మైక్ అనుమతి కోసం సెట్టింగులు తెరవండి.')))}/>}
      {phase==='starting' && <Text accessibilityLiveRegion="polite">{t('Opening the microphone…','మైక్ తెరుస్తోంది…')}</Text>}
      {phase==='ready' && <>
        <Text>{t('Choose the language you will speak.','మీరు మాట్లాడే భాష ఎంచుకోండి.')}</Text>
        {Object.entries(languages).map(([code,label])=><Pressable key={code} accessibilityRole="radio"
          accessibilityState={{checked:language===code}} style={{minHeight:48,justifyContent:'center'}} onPress={()=>setLanguage(code)}>
          <Text style={{fontSize:19}}>{language===code?'●  ':'○  '}{label}</Text></Pressable>)}
        {(language==='en' || language==='hi') && <View style={{flexDirection:'row',alignItems:'center',gap:8}}>
          <Switch accessibilityLabel={t('Mixed English and Hindi recording','ఇంగ్లీష్ మరియు హిందీ కలిపిన రికార్డింగ్')}
            value={mixedSpeech} onValueChange={setMixedSpeech}/>
          <Text>{t('Mixed English and Hindi recording','ఇంగ్లీష్ మరియు హిందీ కలిపిన రికార్డింగ్')}</Text>
        </View>}
        {language==='mwr' && <Text>Marwari speech is experimental. Use English phrases for commands.</Text>}
        <Text>{t('Record up to 30 seconds on this phone. You choose whether to send the clip to your backend for transcription.', 'ఈ ఫోన్‌లో 30 సెకన్ల వరకు రికార్డ్ చేయండి. తర్వాత సర్వర్‌కు పంపాలా అని మీరు ఎంచుకోవచ్చు.')}</Text>
        <Button title={t('Record with microphone','ఈ రికార్డింగ్ ప్రారంభించండి')} onPress={()=>attempt(start)}/>
        <Button title={t('Use phone dictation','ఫోన్‌లోనే వాయిస్ టైపింగ్ ప్రారంభించండి')} onPress={()=>attempt(dictateOffline)}/>
        <TextInput accessibilityLabel={t('Type instead','టైప్ చేయండి')} placeholder={t('Type instead','టైప్ చేయండి')} value={typed} onChangeText={setTyped} maxLength={1500} style={{minHeight:52,borderBottomWidth:1}}/>
        <Button title={t('Use these words','ఈ మాటలు వాడండి')} disabled={!typed.trim()} onPress={()=>attempt(()=>deliver(typed.trim()))}/>
      </>}
      {phase==='dictating' && <Button title={t('Stop dictation','వాయిస్ టైపింగ్ ఆపండి')} onPress={()=>Speech.stop()}/>}
      {phase==='recording' && <>
        <Text accessibilityLiveRegion="polite">{t('Recording. Speak now.', 'రికార్డ్ అవుతోంది. ఇప్పుడు మాట్లాడండి.')}</Text>
        <Button title={t('Stop recording','రికార్డింగ్ ఆపండి')} onPress={()=>attempt(finish)}/>
      </>}
      {phase==='review' && <Button title={t('Send this clip for transcription','లిప్యంతరీకరణకు ఈ క్లిప్ పంపండి')} onPress={()=>attempt(send)}/>}
      {phase==='sending' && <Text accessibilityLiveRegion="polite">{t('Transcribing…','లిప్యంతరీకరణ జరుగుతోంది…')}</Text>}
      {phase==='transcript' && <>
        <Text accessibilityRole="header">{t('Review what Saathi heard','సాథి విన్న మాటలను పరిశీలించండి')}</Text>
        {!!reviewPrompt && <Text>{reviewPrompt}</Text>}
        <TextInput accessibilityLabel={t('Transcript','మాటల వచనం')} value={typed}
          onChangeText={setTyped} maxLength={1500} multiline style={{minHeight:52,borderBottomWidth:1}}/>
        <Button title={t('Use these words','ఈ మాటలు వాడండి')} disabled={!typed.trim()}
          onPress={()=>attempt(()=>deliver(typed.trim(), transcriptLanguage))}/>
        <Button title={t('Record again','మళ్లీ రికార్డ్ చేయండి')} onPress={()=>{setTyped('');setPhase('ready');}}/>
      </>}
      <Button title={t('Close and discard local clip','మూసివేసి స్థానిక క్లిప్ తొలగించండి')} onPress={()=>close().catch(()=>{})}/>
    </ScrollView>
  </Modal>;
}
