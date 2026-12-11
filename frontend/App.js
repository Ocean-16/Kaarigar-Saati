import React, { useCallback, useEffect, useRef, useState } from 'react';
import { BackHandler, Image, Linking, Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import Ionicons from '@expo/vector-icons/Ionicons';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { VoiceInput } from './VoiceInput';
import { useAudioPlayer } from 'expo-audio';
import { File, Paths } from 'expo-file-system';
import { api, getSubmittedListings, uploadPhoto } from './api';

const marketplaces = {
  'Amazon Karigar': 'https://sell.amazon.in/grow-your-business/amazon-karigar',
  Flipkart: 'https://seller.flipkart.com/'
};

const previousScreen = {
  seller: 'market',
  options: 'seller',
  details: 'photo',
  review: 'details',
  approved: 'review'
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
  const [analysis, setAnalysis] = useState(null);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [product, setProduct] = useState('');
  const [approval, setApproval] = useState('');
  const [notice, say] = useState('');
  const [receipt, setReceipt] = useState('');
  const [submittedListings, setSubmittedListings] = useState(null);
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const camera = useRef(null);
  const cameraFrom = useRef('options');
  const photoFrom = useRef('options');
  const onboardingFrom = useRef('seller');
  const [permission, requestCamera] = useCameraPermissions();
  const [cameraReady, setCameraReady] = useState(false);
  const [chat, setChat] = useState(false);
  const [question, setQuestion] = useState('');
  const [replyLanguage, setReplyLanguage] = useState('en');
  const [messages, setMessages] = useState([]);
  const [voiceTarget, setVoiceTarget] = useState(null);
  const [voiceLanguage, setVoiceLanguage] = useState('en');
  const [pending, setPending] = useState(null);
  const player = useAudioPlayer(null);
  const playbackFile = useRef(null);
  useEffect(() => () => {
    if (playbackFile.current?.exists) playbackFile.current.delete();
  }, []);
  const t = (en, te) => lang === 'te' ? te : en;

  const startAnotherListing = useCallback(() => {
    setTitle('');
    setDescription('');
    setUri('');
    setImageId('');
    setAnalysis(null);
    setApproval('');
    setProduct('');
    setReceipt('');
    go('options');
  }, []);

  const backWithinJourney = useCallback(() => {
    if (submittedListings !== null) setSubmittedListings(null);
    else if (chat) setChat(false);
    else if (step === 'camera') go(cameraFrom.current);
    else if (step === 'photo') go(photoFrom.current);
    else if (step === 'onboard') go(onboardingFrom.current);
    else if (step === 'done') go('submitted');
    else if (step === 'submitted') startAnotherListing();
    else if (previousScreen[step]) go(previousScreen[step]);
    else return false;
    say('');
    return true;
  }, [chat, startAnotherListing, step, submittedListings]);

  useEffect(() => {
    const subscription = BackHandler.addEventListener('hardwareBackPress', () =>
      lock.current || backWithinJourney());
    return () => subscription.remove();
  }, [backWithinJourney]);

  async function openSubmissionHistory() {
    const result = await getSubmittedListings();
    setSubmittedListings(result.listings);
  }

  function openOnboarding(from) {
    onboardingFrom.current = from;
    go('onboard');
  }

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
    cameraFrom.current = step;
    if (step !== 'photo') photoFrom.current = step;
    go('camera');
  }
  async function capture_image() {
    if (!camera.current || !cameraReady) return;
    const photo = await camera.current.takePictureAsync({ quality: 0.55 });
    setUri(photo.uri);
    setAnalysis(null);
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

  async function readAloud(text, language=voiceLanguage) {
    const bytes = await api('/voice/speak', { language, text });
    const file = new File(Paths.cache, 'saathi-reply-'+Date.now()+'.wav');
    file.write(bytes);
    player.replace({uri:file.uri});
    if (playbackFile.current?.exists) playbackFile.current.delete();
    playbackFile.current=file;
    player.play();
  }
  const actions = {
    capture: { label:t('Take photo','ఫోటో తీయండి'), allowed:step==='camera' && cameraReady, execute:capture_image },
    retake: { label:t('Retake photo','మళ్లీ తీయండి'), allowed:step==='photo', execute:openCamera },
    approve: { label:t('Approve listing','లిస్టింగ్ ఆమోదించండి'), allowed:step==='review', execute:()=>decide('approve') },
    reject: { label:t('Reject listing','లిస్టింగ్ తిరస్కరించండి'), allowed:['review','approved'].includes(step), execute:()=>decide('reject') },
    talk_to_human: { label:t('Request human help','సహాయం కోరండి'), allowed:!!market, execute:assistance }
  };
  function propose(id, transcript='') {
    if (!actions[id]?.allowed) throw Error(t('That action is unavailable on this screen.','ఈ స్క్రీన్‌లో ఆ చర్య అందుబాటులో లేదు.'));
    setPending({id, transcript, step, product, market});
  }
  async function receiveWords(text, language, stillOpen) {
    if (voiceTarget==='command') {
      const intent=await api('/voice/interpret',{text,language});
      if (!stillOpen()) return;
      if (intent.status!=='matched' || !intent.command) throw Error(intent.prompt || t('Please rephrase the command.','దయచేసి ఆదేశం మళ్లీ చెప్పండి.'));
      propose(intent.command,intent.original);
    } else if (voiceTarget==='title') setTitle(text.slice(0,150));
    else if (voiceTarget==='description') setDescription(text.slice(0,1500));
    else setQuestion(text.slice(0,1500));
  }
  function listen(field) {
    player.pause();
    setVoiceTarget(field);
  }
  async function confirmAction() {
    const action=actions[pending.id];
    setPending(null);
    if (action.allowed && step===pending.step && product===pending.product && market===pending.market) await action.execute();
  }
  function button(label, icon, fn, primary=false, disabled=false) {
    return <Action icon={icon} primary={primary} disabled={busy || disabled} onPress={() => run(fn)}>{label}</Action>;
  }
  const heading = label => <Text accessibilityRole="header" style={styles.heading}>{label}</Text>;
  const photo = uri && <Image accessible accessibilityLabel={t('Your product photo','మీ ఉత్పత్తి ఫోటో')} source={{uri}} style={styles.photo}/>;
  function field(label, value, setter, target) {
    return <View><Text style={styles.label}>{label}</Text>
      <TextInput accessibilityLabel={label} value={value} onChangeText={setter} editable={!busy}
        maxLength={target === 'title' ? 150 : 1500} multiline={target !== 'title'} style={styles.input}/>
      {button(t('Dictate','చెప్పండి')+' · '+label,'mic-outline',()=>listen(target))}</View>;
  }
  const headings = {
    market:t('Where would you like to sell?','మీరు ఎక్కడ అమ్మాలనుకుంటున్నారు?'),
    seller:t('Do you already sell here?','ఇక్కడ ఇప్పటికే అమ్ముతున్నారా?'),
    onboard:t('Prepare to register','నమోదుకు సిద్ధం కండి'), options:t('Your shop','మీ దుకాణం'),
    camera:t('Take a product photo','ఉత్పత్తి ఫోటో తీయండి'), photo:t('Use this photo?','ఈ ఫోటో వాడాలా?'),
    details:t('Describe your product','ఉత్పత్తిని వివరించండి'), review:t('Review your listing','మీ లిస్టింగ్ చూడండి'),
    approved:t('Listing approved','లిస్టింగ్ ఆమోదించారు'), submitted:t('Submitted listing','సమర్పించిన లిస్టింగ్'), done:t('Demo submission complete','డెమో సమర్పణ పూర్తయింది')
  };
  return <SafeAreaView style={styles.safe}><ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.page}>
    <Text style={styles.brand}>Kaarigar Saathi</Text>
    {button(lang==='te'?'English':'తెలుగు','language-outline',()=>{const next=lang==='te'?'en':'te';setLang(next);setVoiceLanguage(next);})}
    {!!market && step!=='market' && submittedListings===null && <Text style={styles.label}>{market}</Text>}
    {heading(submittedListings!==null?t('Submitted listings','సమర్పించిన లిస్టింగులు'):chat?t('Ask Saathi','సాథిని అడగండి'):headings[step])}
    {submittedListings!==null ? <>
      {submittedListings.length===0 && <Text style={styles.body}>{t('No demo listings submitted yet.','ఇంకా డెమో లిస్టింగులు సమర్పించలేదు.')}</Text>}
      {submittedListings.map(item=><View key={item.product_id} style={styles.listingSummary}>
        <Text style={styles.label}>{item.title}</Text>
        <Text style={styles.body}>{item.market}</Text>
        <Text style={styles.body}>{item.description}</Text>
        <Text selectable style={styles.body}>{t('Demo receipt','డెమో రసీదు')} · {item.receipt}</Text>
      </View>)}
      {button(t('Back','వెనక్కి'),'arrow-back',backWithinJourney)}
    </> : chat ? <>
      {messages.map((m,i)=><Text key={i} style={styles.body}>{m}</Text>)}
      {messages.length>0 && button(t('Hear latest reply','చివరి జవాబు వినండి'),'volume-high-outline',()=>readAloud(messages[messages.length-1],replyLanguage))}
      {field(t('Your question','మీ ప్రశ్న'), question, setQuestion,'question')}
      {button(t('Ask Saathi','డెమో సహాయకుడిని అడగండి'),'chatbubble-outline',async()=>{
        const result=await api('/conversation',{market,message:question,language:lang});
        setReplyLanguage(lang);setMessages([...messages,question,result.reply]);setQuestion('');
      },true,!question.trim())}
      {button(t('Request human help (demo)','సహాయం కోరండి (డెమో)'),'people-outline',()=>propose('talk_to_human'))}
      {button(t('Return','తిరిగి వెళ్ళండి'),'arrow-back',()=>setChat(false))}
    </> : <>
      {step==='market' && Object.keys(marketplaces).map(name=><Action key={name} icon="storefront-outline" onPress={()=>{setMarket(name);setMessages([]);say('');go('seller');}}>{name}</Action>)}
      {step==='seller' && <>
        {button(t('I’m new here','ఇక్కడ అమ్మడం నాకు కొత్త'),'person-add-outline',()=>openOnboarding('seller'),true)}
        {button(t('I already sell here','ఇక్కడ ఇప్పటికే అమ్ముతున్నాను'),'storefront-outline',()=>go('options'))}
        {button(t('Change marketplace','వేదిక మార్చండి'),'arrow-back',()=>go('market'))}</>}
      {['options','onboard'].includes(step) && <>
        {step==='onboard' && <><Text style={styles.body}>{market==='Flipkart'?t('Prepare your contact details, pickup address and product details.','సంప్రదింపు వివరాలు, పికప్ చిరునామా, ఉత్పత్తి వివరాలు సిద్ధం చేసుకోండి.'):t('Prepare your craft description and business contact details.','చేతిపని వివరణ, వ్యాపార సంప్రదింపు వివరాలు సిద్ధం చేసుకోండి.')}</Text>
        {button(t('Open registration','నమోదు తెరవండి'),'open-outline',()=>Linking.openURL(marketplaces[market]))}</>}
        {button(t('Photograph a product','ఉత్పత్తి ఫోటో తీయండి'),'camera-outline',openCamera,true)}
        {step==='options' && button(t('Registration help','నమోదు సహాయం'),'list-outline',()=>openOnboarding('options'))}
        {button(t('Seller options','విక్రేత ఎంపికలు'),'arrow-back',()=>go('seller'))}</>}
      {step==='camera' && <>{!chat && <CameraView ref={camera} style={styles.photo} facing="back" onCameraReady={()=>setCameraReady(true)} onMountError={()=>say(t('Camera unavailable','కెమెరా అందుబాటులో లేదు'))}/>}
        {button(t('Capture','ఫోటో తీయి'),'camera',capture_image,true,!cameraReady)}
        {button(t('Cancel','రద్దు'),'arrow-back',()=>go(cameraFrom.current))}</>}
      {step==='photo' && <>{photo}
        {button(t('Use this photo','ఈ ఫోటో వాడండి'),'checkmark-circle-outline',async()=>{const result=await uploadPhoto(uri);setImageId(result.image_id);go('details');},true)}
        {button(t('Retake','మళ్లీ తీయి'),'camera-reverse-outline',openCamera)}</>}
      {step==='details' && <>
          {button(t('Check my product photo','ఫోటోను పరిశీలించు'),'scan-outline',async()=>{
            setAnalysis(await api('/images/'+imageId+'/analysis',{}));
          },false,!imageId)}
          {!!analysis && <>
            <Text style={styles.label}>{t('Photo guidance: review before using','ఫోటో సూచనలు')}</Text>
            <Text style={styles.body}>{analysis.suggestions?.join('\n') || (analysis.success ? 'Review the suggested details below.' : 'Analysis unavailable. Enter your details manually.')}</Text>
            {!!analysis.product_data && <>
              <Text style={styles.body}>{[analysis.product_data.name,analysis.product_data.description].filter(Boolean).join('\n')}</Text>
              {button(t('Use suggested name and description','సూచించిన వివరాలను ఉపయోగించు'),'create-outline',()=>{
                if(analysis.product_data.name)setTitle(analysis.product_data.name.slice(0,150));
                if(analysis.product_data.description)setDescription(analysis.product_data.description.slice(0,1500));
              })}
            </>}
            {analysis.questions_for_artisan?.map((q,i)=><Text key={i} style={styles.body}>{q}</Text>)}
          </>}

        {field(t('Product name','ఉత్పత్తి పేరు'),title,setTitle,'title')}
        {field(t('Product details','ఉత్పత్తి వివరాలు'),description,setDescription,'description')}
        {button(t('Load sample listing','నమూనా లిస్టింగ్ వాడండి'),'document-text-outline',()=>{setTitle(t('Sample cotton scarf','నమూనా నూలు కండువా'));setDescription(t('Sample description: a cotton scarf with a striped border.','నమూనా వివరణ: చారల అంచు ఉన్న నూలు కండువా.'));},false,!!(title||description))}
        {button(t('Preview listing','లిస్టింగ్ చూడండి'),'eye-outline',preview,true)}
        {button(t('Change photo','ఫోటో మార్చండి'),'camera-outline',()=>go('photo'))}</>}
      {['review','approved'].includes(step) && <>{photo}<Text style={styles.label}>{title}</Text><Text style={styles.body}>{description}</Text>
        {button(t('Hear listing in selected voice language','ఎంచుకున్న భాషలో లిస్టింగ్ వినండి'),'volume-high-outline',()=>readAloud((title+'. '+description).slice(0,500)))}
        {step==='review'?button(t('Approve','ఆమోదించు'),'checkmark-circle',()=>propose('approve'),true):
          button(t('Submit demo listing','డెమో లిస్టింగ్ పంపండి'),'send-outline',async()=>{const result=await api('/submissions',{product_id:product,approval_id:approval});setReceipt(result.receipt);go('done');},true)}
        {button(t('Reject and edit','తిరస్కరించి సవరించండి'),'create-outline',()=>propose('reject'))}</>}
      {step==='submitted' && <>{photo}<Text style={styles.label}>{title}</Text><Text style={styles.body}>{description}</Text>
        {button(t('View demo receipt','డెమో రసీదు చూడండి'),'receipt-outline',()=>go('done'),true)}</>}
      {step==='done' && <><Text selectable style={styles.body}>{t('Demo receipt','డెమో రసీదు')} · {receipt}</Text>
        {button(t('Start another listing','మరో లిస్టింగ్ ప్రారంభించండి'),'add-circle-outline',startAnotherListing)}</>}
      {['market','options','done','submitted'].includes(step) &&
        button(t('Submitted listings','సమర్పించిన లిస్టింగులు'),'list-outline',openSubmissionHistory)}
      {['photo','review','approved','done','submitted'].includes(step) &&
        button(t('Back','వెనక్కి'),'arrow-back',backWithinJourney)}
      {['seller','options','onboard','camera','photo','details','review','approved'].includes(step) && button(t('Speak a command','ఆదేశం చెప్పండి'),'mic-outline',()=>listen('command'))}
      {!!market && step!=='market' && button(t('Ask Saathi','సాథిని అడగండి'),'chatbubbles-outline',()=>{if(step==='camera')setCameraReady(false);setChat(true);})}
    </>}
    {voiceTarget && <VoiceInput t={t} target={voiceTarget} language={voiceLanguage} setLanguage={setVoiceLanguage}
      onResult={receiveWords} onClose={()=>setVoiceTarget(null)}/>}
    {pending && !voiceTarget && <Modal visible transparent={false} onRequestClose={()=>setPending(null)}>
      <ScrollView contentContainerStyle={styles.page}>
        {heading(t('Confirm action','చర్యను నిర్ధారించండి'))}
        {!!pending.transcript && <Text style={styles.body}>{pending.transcript}</Text>}
        <Text style={styles.label}>{actions[pending.id].label} · {market}</Text>
        {['approve','reject'].includes(pending.id) && <>{photo}<Text style={styles.label}>{title}</Text><Text style={styles.body}>{description}</Text></>}
        {button(t('Confirm','నిర్ధారించండి'),'checkmark-circle',confirmAction,true)}
        {button(t('Cancel','రద్దు'),'close-circle',()=>setPending(null))}
      </ScrollView>
    </Modal>}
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
  listingSummary:{padding:14,gap:4,borderWidth:1,borderColor:'#63786d',borderRadius:14,backgroundColor:'#fffdf8'},
  photo:{width:'100%',height:300,borderRadius:12},input:{marginVertical:10,padding:14,minHeight:56,fontSize:18,color:'#172e28',borderWidth:1,borderRadius:10,backgroundColor:'white'}
});
