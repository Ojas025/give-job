/* Public Pages client: obtains basic Google identity only. No Gmail scopes or secrets.
 * This is a browser UI session, not a production authorization boundary.
 */
(function(){
 'use strict';
 const login=document.getElementById('googleLogin'), message=document.getElementById('loginMessage');
 const gate=document.getElementById('loginGate'), shell=document.querySelector('.shell');
 let expiryTimer, requestPending=false;
 function setError(msg){message.textContent=msg;login.disabled=false;requestPending=false;}
 function logout(){clearTimeout(expiryTimer);location.reload();}
 async function acceptToken(response){
  try{
   if(response.error||!response.access_token)throw Error('Google sign-in was not completed. Try again.');
   const result=await fetch('https://openidconnect.googleapis.com/v1/userinfo',{headers:{Authorization:'Bearer '+response.access_token},cache:'no-store'});
   if(!result.ok)throw Error('Google could not verify your account. Please try again.');
   const identity=await result.json();
   if(!identity.sub||!identity.email||identity.email_verified!==true)throw Error('A verified Google account is required.');
   profile.name=identity.name||identity.email.split('@')[0];
   profile.intro='';profile.github='';profile.portfolio='';
   signedIn=true;
   document.getElementById('signedInEmail').textContent=identity.email;
   document.getElementById('signOut').onclick=logout;
   gate.hidden=true;shell.hidden=false;
   await refresh();
   expiryTimer=setTimeout(logout,Math.max(1,Math.min(Number(response.expires_in)||3600,3600))*1000);
  }catch(e){signedIn=false;gate.hidden=false;shell.hidden=true;setError(e.message||'Sign-in failed. Try again.');}
 }
 login.onclick=()=>{
  if(requestPending)return;
  const clientId=window.GIVE_JOB_GOOGLE_CLIENT_ID;
  if(!clientId||!clientId.endsWith('.apps.googleusercontent.com')){setError('Google Sign-In is not configured yet.');return;}
  if(!window.google?.accounts?.oauth2){setError('Google Sign-In could not load. Check your connection or browser settings and try again.');return;}
  login.disabled=true;requestPending=true;message.textContent='Opening Google Sign-In…';
  try{
   const client=google.accounts.oauth2.initTokenClient({client_id:clientId,scope:'openid email profile',include_granted_scopes:false,prompt:'select_account',callback:acceptToken,error_callback:()=>setError('Sign-in was cancelled or the popup was blocked. Please try again.')});
   client.requestAccessToken();
  }catch(e){setError('Unable to start Google Sign-In. Please try again.');}
 };
 if(!window.GIVE_JOB_GOOGLE_CLIENT_ID){login.disabled=true;message.textContent='Google OAuth configuration is pending.';}
})();
