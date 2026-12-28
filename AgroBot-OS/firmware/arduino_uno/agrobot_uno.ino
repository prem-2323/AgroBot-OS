// AgroBot OS Arduino Uno adapter. WATER-ONLY proof of concept.
// Existing wires: wheels ENA=5 ENB=6 IN1..4=7,8,9,10.
// Pumps ENA=A4 ENB=A5 IN1..4=A0,A1,A2,A3.
// Optional NEW LED outputs D11,D12 require resistors/drivers.
// Remove L298N EN jumpers, use independent motor/pump power and common GND.
#include <Arduino.h>
#include <stdlib.h>
#include <string.h>

const byte ENA=5, ENB=6, IN1=7, IN2=8, IN3=9, IN4=10;
const byte PENA=A4, PENB=A5, PI1=A0, PI2=A1, PI3=A2, PI4=A3;
const byte LEDL=11, LEDR=12;
const unsigned long COMM_MS=500, MOVE_MS=450, PUMP_MS=3000;
const byte MOTOR_PWM_MAX=190; // calibrate for real battery/motor current.
char lineBuf[72]; byte lineLen=0; bool overflow=false;
bool eStop=true, commLost=true, pL=false, pR=false, ledL=false, ledR=false;
int vL=0, vR=0;
unsigned long lastHeartbeat=0,lastMove=0,pumpLStart=0,pumpRStart=0;

bool linkFresh(unsigned long t){return !commLost && t-lastHeartbeat<=COMM_MS;}
void wheel(byte a,byte b,byte enable,int speed){
  speed=constrain(speed,-100,100);
  if(!speed){analogWrite(enable,0);digitalWrite(a,LOW);digitalWrite(b,LOW);return;}
  digitalWrite(a,speed>0?HIGH:LOW);digitalWrite(b,speed>0?LOW:HIGH);
  analogWrite(enable,map(abs(speed),0,100,0,MOTOR_PWM_MAX));
}
void stopWheels(){
  wheel(IN1,IN2,ENA,0);wheel(IN3,IN4,ENB,0);vL=vR=0;
}
void pump(bool left,bool on,unsigned long t){
  byte en=left?PENA:PENB, a=left?PI1:PI3, b=left?PI2:PI4;
  digitalWrite(en,LOW);
  digitalWrite(a,on?HIGH:LOW);digitalWrite(b,LOW);
  digitalWrite(en,on?HIGH:LOW); // A4/A5 are digital, not PWM.
  if(left){pL=on;pumpLStart=on?t:0;}
  else{pR=on;pumpRStart=on?t:0;}
}
void lights(bool left,bool right){
  ledL=left;ledR=right;
  digitalWrite(LEDL,left?HIGH:LOW);digitalWrite(LEDR,right?HIGH:LOW);
}
void allOff(unsigned long t){
  stopWheels();pump(true,false,t);pump(false,false,t);lights(false,false);
}
bool integer(const char*s,int&v){
  if(!s||!*s)return false;
  char *end;long x=strtol(s,&end,10);
  if(*end||x<-100||x>100)return false;
  v=(int)x;return true;
}
void status(){
  Serial.print(F("STATUS:L="));Serial.print(vL);
  Serial.print(F(",R="));Serial.print(vR);
  Serial.print(F(",PUMP="));Serial.print(pL||pR?1:0);
  Serial.print(F(",LIGHT="));Serial.print(ledL||ledR?1:0);
  Serial.print(F(",ESTOP="));Serial.print(eStop?1:0);
  Serial.print(F(",COMM_TIMEOUT="));Serial.print(commLost?1:0);
  Serial.print(F(",FAULT="));Serial.print(eStop?F("LATCHED"):F("NONE"));
  Serial.print(F(",PUMP_LEFT="));Serial.print(pL?1:0);
  Serial.print(F(",PUMP_RIGHT="));Serial.print(pR?1:0);
  Serial.print(F(",LIGHT_LEFT="));Serial.print(ledL?1:0);
  Serial.print(F(",LIGHT_RIGHT="));Serial.println(ledR?1:0);
}
bool yesNo(const char*s,bool &result){
  if(!strcmp(s,"0")){result=false;return true;}
  if(!strcmp(s,"1")){result=true;return true;}
  return false;
}
void respond(const char*s){Serial.print(F("ACK:"));Serial.println(s);}
void handle(char*s,unsigned long t){
  if(!strcmp(s,"HEARTBEAT")){
    lastHeartbeat=t;commLost=false;respond(s);return;
  }
  if(!strcmp(s,"ESTOP")){
    allOff(t);eStop=true;respond(s);return;
  }
  if(!strcmp(s,"RESET_ESTOP")){
    allOff(t);
    if(!linkFresh(t)){Serial.println(F("ERR:NO_HEARTBEAT"));return;}
    eStop=false;respond(s);return;
  }
  if(!strcmp(s,"STOP")){allOff(t);respond(s);return;}
  if(!strcmp(s,"STATUS")){status();return;}
  if(!strncmp(s,"MOVE:",5)){
    char *sep=strchr(s+5,':');int l=0,r=0;
    if(!sep){Serial.println(F("ERR:BAD_MOVE"));return;}
    *sep='\0';bool valid=integer(s+5,l)&&integer(sep+1,r);*sep=':';
    if(!valid){Serial.println(F("ERR:BAD_MOVE"));return;}
    if(eStop){Serial.println(F("ERR:ESTOP_LATCHED"));return;}
    if(!linkFresh(t)){Serial.println(F("ERR:NO_HEARTBEAT"));return;}
    if(pL||pR){Serial.println(F("ERR:PUMP_ACTIVE"));return;}
    wheel(IN1,IN2,ENA,l);wheel(IN3,IN4,ENB,r);vL=l;vR=r;lastMove=t;
    respond(s);return;
  }
  if(!strncmp(s,"PUMP:",5)||!strncmp(s,"PUMP_LEFT:",10)||
     !strncmp(s,"PUMP_RIGHT:",11)||!strncmp(s,"PUMP_SIDE:",10)){
    bool l=pL,r=pR;
    if(!strncmp(s,"PUMP:",5)){
      if(!yesNo(s+5,l)){Serial.println(F("ERR:BAD_PUMP_ARG"));return;}
      r=l;
    }else if(!strncmp(s,"PUMP_LEFT:",10)){
      if(!yesNo(s+10,l)){Serial.println(F("ERR:BAD_PUMP_ARG"));return;}
    }else if(!strncmp(s,"PUMP_RIGHT:",11)){
      if(!yesNo(s+11,r)){Serial.println(F("ERR:BAD_PUMP_ARG"));return;}
    }else{
      const char *side=s+10;
      if(!strcmp(side,"LEFT")){l=true;r=false;}
      else if(!strcmp(side,"RIGHT")){l=false;r=true;}
      else if(!strcmp(side,"BOTH")){l=r=true;}
      else if(!strcmp(side,"OFF")){l=r=false;}
      else{Serial.println(F("ERR:BAD_PUMP_ARG"));return;}
    }
    if((l||r)&&(eStop||!linkFresh(t)||vL||vR)){
      Serial.println(F("ERR:PUMP_BLOCKED_BY_SAFETY"));return;
    }
    if(l!=pL)pump(true,l,t);if(r!=pR)pump(false,r,t);
    respond(s);return;
  }
  if(!strncmp(s,"LIGHT:",6)||!strncmp(s,"LIGHT_LEFT:",11)||
     !strncmp(s,"LIGHT_RIGHT:",12)||!strncmp(s,"LIGHT_SIDE:",11)){
    bool l=ledL,r=ledR;
    if(!strncmp(s,"LIGHT:",6)){
      if(!yesNo(s+6,l)){Serial.println(F("ERR:BAD_LIGHT_ARG"));return;}
      r=l;
    }else if(!strncmp(s,"LIGHT_LEFT:",11)){
      if(!yesNo(s+11,l)){Serial.println(F("ERR:BAD_LIGHT_ARG"));return;}
    }else if(!strncmp(s,"LIGHT_RIGHT:",12)){
      if(!yesNo(s+12,r)){Serial.println(F("ERR:BAD_LIGHT_ARG"));return;}
    }else{
      const char *side=s+11;
      if(!strcmp(side,"LEFT")){l=true;r=false;}
      else if(!strcmp(side,"RIGHT")){l=false;r=true;}
      else if(!strcmp(side,"BOTH")){l=r=true;}
      else if(!strcmp(side,"OFF")){l=r=false;}
      else{Serial.println(F("ERR:BAD_LIGHT_ARG"));return;}
    }
    if((l||r)&&(eStop||!linkFresh(t))){
      Serial.println(F("ERR:LIGHT_BLOCKED"));return;
    }
    lights(l,r);respond(s);return;
  }
  Serial.println(F("ERR:UNKNOWN_CMD"));
}
void setup(){
  pinMode(ENA,OUTPUT);pinMode(ENB,OUTPUT);
  pinMode(IN1,OUTPUT);pinMode(IN2,OUTPUT);pinMode(IN3,OUTPUT);pinMode(IN4,OUTPUT);
  pinMode(PENA,OUTPUT);pinMode(PENB,OUTPUT);
  pinMode(PI1,OUTPUT);pinMode(PI2,OUTPUT);pinMode(PI3,OUTPUT);pinMode(PI4,OUTPUT);
  pinMode(LEDL,OUTPUT);pinMode(LEDR,OUTPUT);
  allOff(millis());Serial.begin(115200);
  Serial.println(F("EVENT:ARDUINO_UNO_READY_ESTOP_LATCHED"));
}
void loop(){
  unsigned long t=millis();
  while(Serial.available()){
    char c=(char)Serial.read();
    if(c=='\n'){
      if(!overflow){lineBuf[lineLen]='\0';handle(lineBuf,t);}
      lineLen=0;overflow=false;
    }else if(c!='\r'&&!overflow){
      if(lineLen<sizeof(lineBuf)-1)lineBuf[lineLen++]=c;
      else{lineLen=0;overflow=true;Serial.println(F("ERR:CMD_TOO_LONG"));}
    }
  }
  if(!commLost&&t-lastHeartbeat>COMM_MS){
    commLost=true;eStop=true;allOff(t);
    Serial.println(F("EVENT:COMM_TIMEOUT_ESTOP"));
  }
  if((vL||vR)&&t-lastMove>MOVE_MS){
    stopWheels();Serial.println(F("EVENT:MOVE_TIMEOUT"));
  }
  if(pL&&t-pumpLStart>PUMP_MS){
    pump(true,false,t);Serial.println(F("EVENT:LEFT_PUMP_TIMEOUT"));
  }
  if(pR&&t-pumpRStart>PUMP_MS){
    pump(false,false,t);Serial.println(F("EVENT:RIGHT_PUMP_TIMEOUT"));
  }
}