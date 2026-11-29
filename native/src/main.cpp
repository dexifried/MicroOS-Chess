#include <Arduino.h>
#include <TFT_eSPI.h>
#include <XPT2046_Touchscreen.h>
#include <Preferences.h>
#include <ArduinoJson.h>
#include "ChessLocal.h"
#include "Pieces.h"
#include "ChessAssets.h"
#include <esp_system.h>
using namespace chesslocal;
TFT_eSPI lcd; SPIClass ts(HSPI); XPT2046_Touchscreen touch(33,36); Preferences prefs;
struct Raw{int16_t x,y;}; Raw anchor[3]; const int cx[]={47,273,47},cy[]={83,83,192};
Pos pos=start(); std::vector<Pos> history; int sel=-1,level=0, hintF=-1,hintT=-1; bool pressed=false,cal=false,host=false,waiting=false,puzzle=false; int calStep=0; uint32_t lastHost=0, sent=0, nextPing=0; String msg="Tap a piece to learn its moves.",rx,lastPayload; bool retry=false; char board[65]=""; bool flip=false; std::vector<Move> promo; uint8_t remoteTargets[128]{};
String remoteLabels[5],remoteTitle="Chess Academy"; bool remoteMenu=false,remoteLan=false,wasMenu=false; bool disconnectedLan=false;
ChessAssets assets; bool thinking=false, localPending=false; Move pendingMove{}; uint32_t botDue=0;
const char* names[]={"","pawn","knight","bishop","rook","queen","king"};
const char* levels[]={"Beginner","Easy","Medium","Strong"};
const uint16_t BG=0x10c3,LIGHT=0xef5a,DARK=0x74aa,GOLD=0xe64b,GREEN=0x24a8,WHITE=0xffff,BLACK=0x18c3;
int square(int x,int y){int f=(x-4)/25,r=(y-34)/25;return flip?(7-r)*16+7-f:r*16+f;}
void text(int x,int y,const String&s,int font=2){lcd.setTextColor(WHITE,BG);lcd.drawString(s,x,y,font);}
static int tileCache[64]; static String panelCache[8]; static bool firstDraw=true;
static uint16_t tilePixels[625],rowPixels[320];
static uint16_t color565(unsigned r,unsigned g,unsigned b){return ((r>>3)<<11)|((g>>2)<<5)|(b>>3);}
static unsigned red(uint16_t c){return ((c>>11)&31)*255/31;}
static unsigned green(uint16_t c){return ((c>>5)&63)*255/63;}
static unsigned blue(uint16_t c){return (c&31)*255/31;}
static uint16_t blend(uint16_t c, unsigned r,unsigned g,unsigned b,unsigned a){
 return color565((r+red(c)*(255-a)/255),(g+green(c)*(255-a)/255),(b+blue(c)*(255-a)/255));
}
void invalidate(){firstDraw=true;for(int&i:tileCache)i=-999;for(auto &s:panelCache)s="";}
template<typename F> void region(int x,int y,int w,int h,F fn){
 TFT_eSprite hi(&lcd);hi.setColorDepth(16);
 if(!hi.createSprite(w*2,h*2)){Serial.println("UI_2X_ALLOC_FAIL");return;}
 hi.fillSprite(BG);hi.setTextWrap(false);fn(hi);
 for(int j=0;j<h;j++){
  for(int i=0;i<w;i++){uint16_t a=hi.readPixel(i*2,j*2),b=hi.readPixel(i*2+1,j*2),c=hi.readPixel(i*2,j*2+1),d=hi.readPixel(i*2+1,j*2+1);
   rowPixels[i]=color565((red(a)+red(b)+red(c)+red(d)+2)/4,(green(a)+green(b)+green(c)+green(d)+2)/4,(blue(a)+blue(b)+blue(c)+blue(d)+2)/4);}
  lcd.pushImage(x,y+j,w,1,rowPixels);
 }
 hi.deleteSprite();
}
void panel(int id,int x,int y,int w,int h,const String& value,bool btn=false){
 if(!firstDraw&&panelCache[id]==value)return;
 panelCache[id]=value;
 region(x,y,w,h,[&](TFT_eSprite& sp){
  if(btn&&value.length()){sp.fillRoundRect(0,0,w*2,h*2,8,0x3aa9);sp.setTextColor(WHITE,0x3aa9);sp.setTextSize(2);sp.drawString(value,10,10,2);}
  else if(!btn){sp.setTextColor(WHITE,BG);sp.setTextSize(2);
   if(id==0){sp.drawString(value,8,8,2);sp.drawString(host?"LINK":"LOCAL",544,10,2);}
   else {String line;int yy=0;for(unsigned i=0;i<value.length();i++){char c=value[i];if(line.length()>=15&&(c==' '||line.length()>=18)){sp.drawString(line,2,yy,1);yy+=24;line="";if(yy>=h*2)break;}if(c!=' '||line.length())line+=c;}if(line.length()&&yy<h*2)sp.drawString(line,2,yy,1);}
  }
 });
}
void draw(){
 if(firstDraw){lcd.fillScreen(BG);}
 bool menu=host&&remoteMenu;
 if(menu!=wasMenu){for(int&i:tileCache)i=-999;for(auto& p:panelCache)p="";wasMenu=menu;}
 panel(0,0,0,320,32,host?remoteTitle:"Chess Academy");
 if(menu){
  String content=remoteTitle+"|"+msg;
  if(panelCache[7]!=content||firstDraw){
   panelCache[7]=content;
   lcd.fillRect(0,34,204,200,BG);
   region(4,40,200,52,[&](TFT_eSprite& sp){sp.setTextColor(0xaed1, BG);sp.setTextSize(2);sp.drawString("CHESS",12,0,4);sp.drawString("ACADEMY",12,48,2);});
   region(4,110,200,44,[&](TFT_eSprite& sp){sp.setTextColor(WHITE,BG);sp.setTextSize(2);sp.drawString(remoteTitle,12,8,2);});
  }
 }else {

 auto moves=host?std::vector<Move>{}:legal(pos);
 for(int r=0;r<8;r++)for(int f=0;f<8;f++){int i=flip?(7-r)*16+7-f:r*16+f,x=4+25*f,y=34+25*r;
 bool highlighted=i==sel||i==hintF||i==hintT;uint16_t col=highlighted?GOLD:((r+f)&1)?DARK:LIGHT;
 int a=pos.b[i];if(host){char c=board[r*8+f];const char* chars=" PNBRQKpnbrqk";const char* k=strchr(chars,c);a=k?(int)(k-chars):0;if(a>6)a=-(a-6);}
 bool target=host?remoteTargets[i]:false;if(!host)for(auto m:moves)if(m.f==sel&&m.t==i)target=true;
 int sig=(a+6)|(highlighted?16:0)|(target?32:0)|(assets.ready?64:0);
 if(!firstDraw&&tileCache[r*8+f]==sig)continue;tileCache[r*8+f]=sig;
 int idx=(a>0?0:6)+abs(a)-1;
 for(int py=0;py<25;py++)for(int px=0;px<25;px++){int j=py*25+px;uint16_t c=col;
  if(a&&assets.ready){auto q=assets.pieces[idx][j];c=blend(c,q.r,q.g,q.b,q.a);}
  else if(a&&px>=1&&px<=23&&py>=1&&py<=23){int q=(py-1)*3+(px-1)/8;int m=128>>((px-1)%8);if(pgm_read_byte(&PIECE_OUTLINE[idx][q])&m)c=a>0?BLACK:WHITE;if(pgm_read_byte(&PIECE_FILL[idx][q])&m)c=a>0?WHITE:BLACK;}
  if(target){unsigned coverage=0;for(int sy=0;sy<2;sy++)for(int sx=0;sx<2;sx++){int dx=px*2+sx-24,dy=py*2+sy-24;if(dx*dx+dy*dy<=36)coverage++;}if(coverage){unsigned alpha=coverage*255/4;c=blend(c,red(GREEN)*alpha/255,green(GREEN)*alpha/255,blue(GREEN)*alpha/255,alpha);}}
  tilePixels[j]=c;
 }
 lcd.pushImage(x,y,25,25,tilePixels);
 }
 }
 const char* labels[]={ "New game",levels[level],"Hint",host&&retry?"Retry":"Undo",host?"Daily puzzle":"Offline play"};
 if(host)for(int i=0;i<5;i++)labels[i]=remoteLabels[i].c_str();
 if(!promo.empty()){labels[0]="Queen";labels[1]="Rook";labels[2]="Bishop";labels[3]="Knight";labels[4]="";}
 for(int i=0;i<5;i++)panel(i+1,210,34+i*30,106,27,labels[i],true);
 panel(6,210,184,106,56,msg);
 firstDraw=false;
}
void refreshAssets(){for(int&i:tileCache)i=-999;draw();}
void sendTap(int x,int y){Serial.printf("T %d %d\n",x,y);waiting=true;sent=millis();}
bool terminal(){auto v=legal(pos);if(v.empty()){msg=check(pos,pos.turn)?(pos.turn==1?"Checkmate. Bot wins.":"Checkmate! You win."):"Stalemate. Draw.";return true;}if(dead(pos)||pos.half>=150){msg="Draw.";return true;}return false;}
void doMove(Move m){
 if(history.size()>=220){msg="Game limit. Start again.";draw();return;}
 history.push_back(pos);pos=apply(pos,m);sel=hintF=hintT=-1;promo.clear();msg="Good. Watch for threats.";
 if(!terminal()){msg="Computer thinking...";localPending=true;botDue=millis()+2000u+esp_random()%8001u;draw();pendingMove=best(pos,level);}else draw();
}
void botTick(){if(host||!localPending||(int32_t)(millis()-botDue)<0)return;localPending=false;if(pendingMove.f>=0){history.push_back(pos);pos=apply(pos,pendingMove);}msg=check(pos,1)?"Check! Protect your king.":"Your turn. Find a move.";terminal();draw();}
void localTap(int x,int y){
 if(localPending){if(x>=210&&y>=34&&y<62)localPending=false;else return;}
 if(x>=210){if(!promo.empty()){int j=(y-34)/30;if(y>=34&&y<152&&j>=0&&j<4)doMove(promo[j]);return;}
 if(y>=34&&y<62){pos=start();history.clear();sel=hintF=hintT=-1;msg="New game. Your turn.";}
 else if(y>=64&&y<92){level=(level+1)%4;msg="Difficulty changed.";}
 else if(y>=94&&y<122&&!terminal()){auto m=best(pos,2);hintF=m.f;hintT=m.t;msg="Try the gold move.";}
 else if(y>=124&&y<152&&history.size()>=2){history.pop_back();pos=history.back();history.pop_back();sel=hintF=hintT=-1;msg="Try another move.";}
 else if(y>=154&&y<182)msg="USB PC adds Stockfish and puzzles.";draw();return;}
 if(x<4||x>=204||y<34||y>=234||pos.turn!=1||!promo.empty()||terminal())return;int i=square(x,y);if(pos.b[i]>0){sel=i;hintF=hintT=-1;msg=String("Your ")+names[abs(pos.b[i])]+". Green dots are legal.";draw();return;}
 auto v=legal(pos);std::vector<Move> choices;for(auto m:v)if(m.f==sel&&m.t==i)choices.push_back(m);
 if(choices.size()==1)doMove(choices[0]);else if(choices.size()>1){promo=choices;msg="Choose a piece.";draw();}else{msg="That move is not legal.";draw();}
}
void handle(const String&s){StaticJsonDocument<1024>d;if(deserializeJson(d,s))return;const char* b=d["b"];if(!b||strlen(b)!=64)return;if(cal)return; localPending=false; disconnectedLan=false; bool prev=host;host=true;lastHost=millis();waiting=false;if(prev&&lastPayload==s&&msg!="PC disconnected. Reconnecting...")return;lastPayload=s;strcpy(board,b);remoteMenu=d["menu"]|false;remoteTitle=String((const char*)(d["title"]|"Chess Academy"));remoteLan=remoteTitle=="Local match";
 const char* defaults[]={"New game",levels[level],"Hint","Undo","Daily puzzle"};
 for(int i=0;i<5;i++)remoteLabels[i]=String((const char*)(d["labels"][i]|defaults[i]));
 retry=d["retry"]|false;thinking=d["thinking"]|false;flip=d["flip"]|false;sel=d["sel"]|-1;hintF=d["hf"]|-1;hintT=d["ht"]|-1;level=d["level"]|0;msg=String((const char*)(d["msg"]|"Your turn"));memset(remoteTargets,0,sizeof(remoteTargets));for(int n:d["targets"].as<JsonArray>())if(on(n))remoteTargets[n]=1;promo.clear();if(d["promotion"]|false)for(int pr:{Q,R,B,N})promo.push_back({0,0,(int8_t)pr,0});draw();}
void calDraw(){lcd.fillScreen(BG);text(10,8,"Touch the yellow target");lcd.drawCircle(cx[calStep],cy[calStep],12,GOLD);lcd.fillCircle(cx[calStep],cy[calStep],4,GOLD);}
bool validCal(){float ax=anchor[1].x-anchor[0].x,ay=anchor[1].y-anchor[0].y,bx=anchor[2].x-anchor[0].x,by=anchor[2].y-anchor[0].y;return fabsf(ax*by-ay*bx)>100000;}
void setup(){Serial.begin(115200);pinMode(21,OUTPUT);digitalWrite(21,HIGH);lcd.init();lcd.setRotation(1);lcd.setTextWrap(false);lcd.setSwapBytes(true);invalidate();assets.begin();ts.begin(25,39,32,33);touch.begin(ts);touch.setRotation(0);prefs.begin("microos-chess",true);if(prefs.getBytesLength("touch3")==sizeof(anchor))prefs.getBytes("touch3",anchor,sizeof(anchor));prefs.end();if(!validCal()){prefs.begin("microos-hermes",true);if(prefs.getBytesLength("touch3")==sizeof(anchor))prefs.getBytes("touch3",anchor,sizeof(anchor));prefs.end();}cal=!validCal();if(cal)calDraw();else draw();Serial.printf("CHESS_NATIVE_READY calibrated=%d\n",!cal);Serial.println("CHESS_NATIVE_READY");}
void loop(){while(Serial.available()){char c=Serial.read();if(c=='\n'){if(rx.length()){bool before=assets.ready;if(!assets.command(rx))handle(rx);else if(!before&&assets.ready&&!cal)refreshAssets();}rx="";}else if(rx.length()<1000&&c!='\r')rx+=c;else if(rx.length()>=1000)rx="";}
 botTick();uint32_t now=millis();if(now-nextPing>=1500){nextPing=now;Serial.println("PING");}if(host&&now-lastHost>6500&&!disconnectedLan){if(remoteLan){disconnectedLan=true;waiting=false;msg="PC disconnected. Reconnecting...";draw();}else{host=false;remoteMenu=false;thinking=false;lastPayload="";flip=false;waiting=false;pos=start();history.clear();promo.clear();sel=hintF=hintT=-1;msg="Offline game ready.";draw();}}if(waiting&&now-sent>5500){waiting=false;msg="PC busy. Try again.";draw();}
 bool down=touch.touched();if(down&&!pressed){TS_Point p=touch.getPoint();if(cal){anchor[calStep++]={(int16_t)p.x,(int16_t)p.y};if(calStep==3){if(validCal()){prefs.begin("microos-chess",false);prefs.putBytes("touch3",anchor,sizeof(anchor));prefs.end();cal=false;draw();}else{calStep=0;calDraw();}}else calDraw();}
 else {float ax=anchor[1].x-anchor[0].x,ay=anchor[1].y-anchor[0].y,bx=anchor[2].x-anchor[0].x,by=anchor[2].y-anchor[0].y,dx=p.x-anchor[0].x,dy=p.y-anchor[0].y,det=ax*by-ay*bx;int x=constrain(int(cx[0]+(dx*by-dy*bx)/det*(cx[1]-cx[0])),0,319),y=constrain(int(cy[0]+(ax*dy-ay*dx)/det*(cy[2]-cy[0])),0,239);
 if(host){if(!disconnectedLan&&!waiting&&(!thinking||(x>=210&&(y>=34&&y<62||y>=154&&y<182))))sendTap(x,y);}else localTap(x,y);}}
 pressed=down;delay(15);}
