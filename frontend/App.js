import React, { useRef, useState } from 'react';
import { Image, Linking, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@expo/vector-icons/Ionicons';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { ExpoSpeechRecognitionModule as Speech, useSpeechRecognitionEvent } from 'expo-speech-recognition';
import { api, uploadPhoto } from './api';

const marketplaces = {
  'Amazon Karigar': 'https://sell.amazon.in/grow-your-business/amazon-karigar',
  Flipkart: 'https://seller.flipkart.com/'
};

function Action({ icon, children, onPress, disabled, primary }) {
  return <Pressable accessibilityRole="button" accessibilityState={{ disabled: !!disabled }}
    disabled={disabled} onPress={onPress}
    style={({ pressed }) => [styles.action, primary && styles.primary, (pressed || disabled) && styles.dim]}>
    <Ionicons accessible={false} name={icon} size={26} color={primary ? 'white' : '#245447'} />
    <Text style={[styles.buttonText, primary && styles.white]}>{children}</Text>
  </Pressable>;
}

function Journey() {
  const [step, go] = useState('market');
  const [market, setMarket] = useState('');
  const [lang, setLang] = useState('en');
  const [uri, setUri] = useState('');
  const [imageId, setImageId] = useState('');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [product, setProduct] = useState('');
  const [approval, setApproval] = useState('');
  const [notice, say] = useState('');
  const [receipt, setReceipt] = useState('');
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const camera = useRef(null);
  const [permission, requestCamera] = useCameraPermissions();
  const [cameraReady, setCameraReady] = useState(false);
  const [chat, setChat] = useState(false);
  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState([]);
  const [listening, setListening] = useState(false);
  const voiceTarget = useRef(null);
  const t = (en, te) => lang === 'te' ? te : en;

  async function run(fn) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    say('');
    try { await fn(); }
    catch (error) { say(error.message || t('Please try again.', 'మళ్లీ ప్రయత్నించండి.')); }
    finally { lock.current = false; setBusy(false); }
  }

  async function openCamera() {
    if (!permission?.granted && !(await requestCamera()).granted) {
      say(t('Allow camera access in Settings to take a photo.', 'ఫోటో కోసం సెట్టింగ్స్‌లో కెమెరా అనుమతి ఇవ్వండి.'));
      return;
    }
    setCameraReady(false);
    go('camera');
  }
  async function capture_image() {
    if (!camera.current || !cameraReady) return;
    const photo = await camera.current.takePictureAsync({ quality: 0.55 });
    setUri(photo.uri);
    setImageId('');
    go('photo');
  }
  async function preview() {
    if (!title.trim() || !description.trim()) throw Error(t('Enter a title and description.', 'పేరు, వివరణ ఇవ్వండి.'));
    const result = await api('/products', { market, title, description, image_id: imageId });
    setProduct(result.product_id);
    setApproval('');
    go('review');
  }
  async function decide(decision) {
    const result = await api('/products/' + product + '/decision', { decision });
    setApproval(result.approval_id);
    go(decision === 'approve' ? 'approved' : 'details');
  }
  async function assistance() {
    const result = await api('/assistance', { market, language: lang, message: question.trim() || 'Help with ' + step });
    say(t('Demo help request saved. Reference ', 'డెమో సహాయ అభ్యర్థన సంఖ్య ') + result.ticket.slice(0, 8));
  }

  // A teammate can supply canonical commands at this boundary.
  async function command(text) {
    const word = text.toLowerCase().replace(/[.!?।]+$/u, '').trim();
    if (['talk to human','talk to a human','సహాయం'].includes(word)) return assistance();
    if (step === 'camera' && ['capture','ఫోటో తీయి'].includes(word)) return capture_image();
    if (step === 'photo' && ['retake','మళ్లీ తీయి'].includes(word)) return openCamera();
    if (step === 'review' && ['approve','ఆమోదించు'].includes(word)) return decide('approve');
    if (step === 'review' && ['reject','తిరస్కరించు'].includes(word)) return decide('reject');
    say(t('Command unclear. Try again or use a button.', 'ఆదేశం అర్థం కాలేదు. మళ్లీ చెప్పండి లేదా బటన్ నొక్కండి.'));
  }
  useSpeechRecognitionEvent('result', event => {
    if (!event.isFinal || !voiceTarget.current) return;
    const text = event.results[0]?.transcript?.trim();
    const field = voiceTarget.current;
    voiceTarget.current = null;
    if (!text) return;
    if (field === 'command') run(() => command(text));
    else if (field === 'title') setTitle(text.slice(0,150));
    else if (field === 'description') setDescription(text.slice(0,1500));
    else setQuestion(text.slice(0,1500));
  });
  useSpeechRecognitionEvent('end', () => { setListening(false); voiceTarget.current = null; });
  useSpeechRecognitionEvent('error', () => { setListening(false); say(t('Voice unavailable. Try again or use the screen controls.', 'వాయిస్ అందుబాటులో లేదు. బటన్లు ఉపయోగించండి.')); });
  async function listen(field) {
    if (!(await Speech.requestPermissionsAsync()).granted) throw Error(t('Microphone permission is needed for voice input.', 'వాయిస్ కోసం మైక్ అనుమతి అవసరం.'));
    voiceTarget.current = field;
    Speech.start({ lang: lang === 'te' ? 'te-IN' : 'en-IN', interimResults: false });
    setListening(true);
  }
  function button(label, icon, fn, primary=false, disabled=false) {
    return <Action icon={icon} primary={primary} disabled={busy || listening || disabled} onPress={() => run(fn)}>{label}</Action>;
  }
  const heading = label => <Text accessibilityRole="header" style={styles.heading}>{label}</Text>;
  const photo = uri && <Image accessible accessibilityLabel={t('Your product photo','మీ ఉత్పత్తి ఫోటో')} source={{uri}} style={styles.photo}/>;
  function field(label, value, setter, target) {
    return <View><Text style={styles.label}>{label}</Text>
      <TextInput accessibilityLabel={label} value={value} onChangeText={setter} editable={!busy && !listening}
        maxLength={target === 'title' ? 150 : 1500} multiline={target !== 'title'} style={styles.input}/>
      {button(t('Dictate','చెప్పండి')+' · '+label,'mic-outline',()=>listen(target))}</View>;
  }
  const headings = {
    market:t('Where would you like to sell?','మీరు ఎక్కడ అమ్మాలనుకుంటున్నారు?'),
    seller:t('Do you already sell here?','ఇక్కడ ఇప్పటికే అమ్ముతున్నారా?'),
    onboard:t('Prepare to register','నమోదుకు సిద్ధం కండి'), options:t('Your shop','మీ దుకాణం'),
    camera:t('Take a product photo','ఉత్పత్తి ఫోటో తీయండి'), photo:t('Use this photo?','ఈ ఫోటో వాడాలా?'),
    details:t('Describe your product','ఉత్పత్తిని వివరించండి'), review:t('Review your listing','మీ లిస్టింగ్ చూడండి'),
    approved:t('Listing approved','లిస్టింగ్ ఆమోదించారు'), done:t('Demo submission complete','డెమో సమర్పణ పూర్తయింది')
  };
  return <SafeAreaView style={styles.safe}><ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.page}>
    <Text style={styles.brand}>Kaarigar Saathi</Text>
    {button(lang==='te'?'English':'తెలుగు','language-outline',()=>setLang(lang==='te'?'en':'te'))}
    {!!market && step!=='market' && <Text style={styles.label}>{market}</Text>}
    {heading(chat?t('Ask Saathi','సాథిని అడగండి'):headings[step])}
    {chat ? <>
      {messages.map((m,i)=><Text key={i} style={styles.body}>{m}</Text>)}
      {field(t('Your question','మీ ప్రశ్న'), question, setQuestion,'question')}
      {button(t('Ask demo assistant','డెమో సహాయకుడిని అడగండి'),'chatbubble-outline',async()=>{
        const result=await api('/conversation',{market,message:question,language:lang});
        setMessages([...messages,question,result.reply]);setQuestion('');
      },true,!question.trim())}
      {button(t('Request human help (demo)','సహాయం కోరండి (డెమో)'),'people-outline',assistance)}
      {button(t('Return','తిరిగి వెళ్ళండి'),'arrow-back',()=>setChat(false))}
    </> : <>
      {step==='market' && Object.keys(marketplaces).map(name=><Action key={name} icon="storefront-outline" onPress={()=>{setMarket(name);setMessages([]);say('');go('seller');}}>{name}</Action>)}
      {step==='seller' && <>
        {button(t('I’m new here','ఇక్కడ అమ్మడం నాకు కొత్త'),'person-add-outline',()=>go('onboard'),true)}
        {button(t('I already sell here','ఇక్కడ ఇప్పటికే అమ్ముతున్నాను'),'storefront-outline',()=>go('options'))}
        {button(t('Change marketplace','వేదిక మార్చండి'),'arrow-back',()=>go('market'))}</>}
      {['options','onboard'].includes(step) && <>
        {step==='onboard' && <><Text style={styles.body}>{market==='Flipkart'?t('Prepare your contact details, pickup address and product details.','సంప్రదింపు వివరాలు, పికప్ చిరునామా, ఉత్పత్తి వివరాలు సిద్ధం చేసుకోండి.'):t('Prepare your craft description and business contact details.','చేతిపని వివరణ, వ్యాపార సంప్రదింపు వివరాలు సిద్ధం చేసుకోండి.')}</Text>
        {button(t('Open registration','నమోదు తెరవండి'),'open-outline',()=>Linking.openURL(marketplaces[market]))}</>}
        {button(t('Photograph a product','ఉత్పత్తి ఫోటో తీయండి'),'camera-outline',openCamera,true)}
        {step==='options' && button(t('Registration help','నమోదు సహాయం'),'list-outline',()=>go('onboard'))}
        {button(t('Seller options','విక్రేత ఎంపికలు'),'arrow-back',()=>go('seller'))}</>}
      {step==='camera' && <>{!chat && <CameraView ref={camera} style={styles.photo} facing="back" onCameraReady={()=>setCameraReady(true)} onMountError={()=>say(t('Camera unavailable','కెమెరా అందుబాటులో లేదు'))}/>}
        {button(t('Capture','ఫోటో తీయి'),'camera',capture_image,true,!cameraReady)}
        {button(t('Cancel','రద్దు'),'arrow-back',()=>go(uri?'photo':'options'))}</>}
      {step==='photo' && <>{photo}
        {button(t('Use this photo','ఈ ఫోటో వాడండి'),'checkmark-circle-outline',async()=>{const result=await uploadPhoto(uri);setImageId(result.image_id);go('details');},true)}
        {button(t('Retake','మళ్లీ తీయి'),'camera-reverse-outline',openCamera)}</>}
      {step==='details' && <>
        {field(t('Product name','ఉత్పత్తి పేరు'),title,setTitle,'title')}
        {field(t('Product details','ఉత్పత్తి వివరాలు'),description,setDescription,'description')}
        {button(t('Load sample listing','నమూనా లిస్టింగ్ వాడండి'),'document-text-outline',()=>{setTitle(t('Sample cotton scarf','నమూనా నూలు కండువా'));setDescription(t('Sample description: a cotton scarf with a striped border.','నమూనా వివరణ: చారల అంచు ఉన్న నూలు కండువా.'));},false,!!(title||description))}
        {button(t('Preview listing','లిస్టింగ్ చూడండి'),'eye-outline',preview,true)}
        {button(t('Change photo','ఫోటో మార్చండి'),'camera-outline',()=>go('photo'))}</>}
      {['review','approved'].includes(step) && <>{photo}<Text style={styles.label}>{title}</Text><Text style={styles.body}>{description}</Text>
        {step==='review'?button(t('Approve','ఆమోదించు'),'checkmark-circle',()=>decide('approve'),true):
          button(t('Submit demo listing','డెమో లిస్టింగ్ పంపండి'),'send-outline',async()=>{const result=await api('/submissions',{product_id:product,approval_id:approval});setReceipt(result.receipt);go('done');},true)}
        {button(t('Reject and edit','తిరస్కరించి సవరించండి'),'create-outline',()=>decide('reject'))}</>}
      {step==='done' && <><Text selectable style={styles.body}>{t('Demo receipt','డెమో రసీదు')} · {receipt}</Text>
        {button(t('Start another listing','మరో లిస్టింగ్ ప్రారంభించండి'),'add-circle-outline',()=>{setTitle('');setDescription('');setUri('');setImageId('');setApproval('');setProduct('');go('market');})}</>}
      {['camera','photo','review'].includes(step) && button(t('Speak a command','ఆదేశం చెప్పండి'),'mic-outline',()=>listen('command'))}
      {!!market && step!=='market' && button(t('Ask Saathi','సాథిని అడగండి'),'chatbubbles-outline',()=>{if(step==='camera')setCameraReady(false);setChat(true);})}
    </>}
    {listening && <Action icon="stop-circle-outline" onPress={()=>Speech.stop()}>{t('Stop listening','వినడం ఆపు')}</Action>}
    {!!(notice || busy) && <Text accessibilityRole="alert" accessibilityLiveRegion="polite" style={styles.body}>{notice||t('Working…','దయచేసి వేచి ఉండండి…')}</Text>}
  </ScrollView></SafeAreaView>;
}

export default function App(){return <SafeAreaProvider><Journey/></SafeAreaProvider>;}

const styles=StyleSheet.create({
  safe:{flex:1,backgroundColor:'#faf7ef'},page:{padding:22,gap:14,paddingBottom:48,width:'100%',maxWidth:640,alignSelf:'center'},
  brand:{fontSize:20,fontWeight:'700',color:'#285547'},heading:{fontSize:32,fontWeight:'700',color:'#172e28'},
  label:{fontSize:20,fontWeight:'600',color:'#20372e'},body:{fontSize:18,lineHeight:28,color:'#243a32'},
  action:{minHeight:56,padding:14,borderRadius:14,borderWidth:1,borderColor:'#63786d',backgroundColor:'#fffdf8',flexDirection:'row',gap:12,alignItems:'center'},
  primary:{backgroundColor:'#245447'},dim:{opacity:0.6},buttonText:{flexShrink:1,fontSize:18,fontWeight:'600',color:'#234737'},white:{color:'white'},
  photo:{width:'100%',height:300,borderRadius:12},input:{marginVertical:10,padding:14,minHeight:56,fontSize:18,color:'#172e28',borderWidth:1,borderRadius:10,backgroundColor:'white'}
});
