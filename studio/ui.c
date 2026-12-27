#include "ui.h"

typedef uint8_t U8;
typedef struct { U8 *px; } Screen;
_Static_assert(sizeof(UiConfig)==48 && sizeof(UiData)==35 && sizeof(UiState)==3,
               "unexpected packing");
unsigned ui_abi(void) { return 0x01003023u; }

static int count(const UiConfig *c) { return c->count && c->count<=4 ? c->count : 1; }
static int app(const UiConfig *c, int i) {
    return i >= 0 && i < count(c) && c->order[i] < APP_COUNT ? c->order[i] : RESOURCES;
}

int ui_event(UiState *s, UiConfig *c, int event) {
    int n=count(c);
    if (s->cursor>=n) s->cursor=0;
    int a=app(c,s->cursor);
    if (event==BACK || event==HOME) { s->opened=0; s->option=0; return REDRAW; }
    int direction = event==PREV || event==UP ? -1 : event==NEXT || event==DOWN ? 1 : 0;
    if (!s->opened) {
        if (event==SELECT) { s->opened=1; s->option=0; }
        else if (!c->list && n>2 && (event==UP || event==DOWN)) {
            int other=(s->cursor+2)%4;
            s->cursor=(U8)(other<n ? other : 2);
        } else s->cursor=(U8)((s->cursor+n+direction)%n);
    } else if (a==SETTINGS) {
        if (event==SELECT) {
            if (s->option==0) c->theme=(U8)((c->theme+1)%UI_THEME_COUNT);
            if (s->option==1) c->list=!c->list;
            if (s->option==2) c->view=(U8)((c->view+1)%3);
            return SAVE_CONFIG;
        }
        s->option=(U8)((s->option+3+direction)%3);
    } else if (a==RESOURCES && (direction || event==SELECT)) {
        if (event==SELECT) direction=1;
        c->view=(U8)((c->view+3+direction)%3);
        return SAVE_CONFIG;
    } else if (event==SELECT) {
        s->opened=0;
        if (a==RADIO || a==MUSIC) return GIVE_DISPLAY_TO_SPEAKER;
    }
    return REDRAW;
}

/* Proposed closures from adapter/CONTACTS.md. Never assume a ground return.
 * A platform reader must supply an unambiguous snapshot or UNKNOWN. */
static int contact_key(unsigned terminals) {
    switch (terminals) {
        case UI_OUTER_BOTTOM | UI_INNER_TOP:    return UP;
        case UI_OUTER_BOTTOM | UI_INNER_MIDDLE: return PREV;
        case UI_OUTER_BOTTOM | UI_INNER_BOTTOM: return DOWN;
        case UI_OUTER_BOTTOM | UI_OUTER_TOP:    return SELECT;
        case UI_OUTER_BOTTOM | UI_OUTER_MIDDLE: return NEXT;
        case UI_B_LEFT | UI_B_RIGHT:            return BACK;
        default: return 0;
    }
}

int ui_sample_contacts(UiState *s, UiConfig *c, UiContactFilter *filter,
                       unsigned terminals, uint32_t now_ms) {
    int key=contact_key(terminals);
    if (!filter->seen || filter->terminals!=terminals) {
        filter->seen=1;
        filter->terminals=terminals;
        filter->since_ms=now_ms;
        if (terminals && !key) filter->ready=0;
        return UI_NO_EVENT;
    }
    if ((uint32_t)(now_ms-filter->since_ms)<20u) return UI_NO_EVENT;
    if (!terminals) filter->ready=1;
    if (!key || !filter->ready) return UI_NO_EVENT;
    filter->ready=0;
    /* A redirected panel cannot control the factory audio UI. Keep streaming. */
    int a=app(c,s->cursor);
    if (s->opened && key==SELECT && (a==MUSIC || a==RADIO)) key=BACK;
    return ui_event(s,c,key);
}

/* Original five-column glyphs. Rows use five low bits, most significant on left. */
static const char alphabet[]="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789%:.-/<>+ ";
static const U8 glyphs[][7]={
 {14,17,17,31,17,17,17},{30,17,17,30,17,17,30},{15,16,16,16,16,16,15},
 {30,17,17,17,17,17,30},{31,16,16,30,16,16,31},{31,16,16,30,16,16,16},
 {15,16,16,19,17,17,15},{17,17,17,31,17,17,17},{14,4,4,4,4,4,14},
 {7,2,2,2,2,18,12},{17,18,20,24,20,18,17},{16,16,16,16,16,16,31},
 {17,27,21,21,17,17,17},{17,25,25,21,19,19,17},{14,17,17,17,17,17,14},
 {30,17,17,30,16,16,16},{14,17,17,17,21,18,13},{30,17,17,30,20,18,17},
 {15,16,16,14,1,1,30},{31,4,4,4,4,4,4},{17,17,17,17,17,17,14},
 {17,17,17,17,17,10,4},{17,17,17,21,21,27,17},{17,17,10,4,10,17,17},
 {17,17,10,4,4,4,4},{31,1,2,4,8,16,31},
 {14,17,17,17,17,17,14},{4,12,4,4,4,4,14},{14,17,1,2,4,8,31},
 {30,1,1,14,1,1,30},{2,6,10,18,31,2,2},{31,16,16,30,1,1,30},
 {14,16,16,30,17,17,14},{31,1,2,4,8,8,8},{14,17,17,14,17,17,14},
 {14,17,17,15,1,1,14},{25,25,2,4,8,19,19},{0,4,4,0,4,4,0},
 {0,0,0,0,0,6,6},{0,0,0,14,0,0,0},{1,1,2,4,8,16,16},
 {2,4,8,16,8,4,2},{8,4,2,1,2,4,8},{0,4,4,31,4,4,0},{0}
};
_Static_assert(sizeof glyphs / 7 == sizeof alphabet - 1, "font missing glyph");

static void box(Screen p,int x,int y,int w,int h,int ink) {
    int right=x+w, bottom=y+h;
    if(x<0)x=0;
    if(y<0)y=0;
    if(right>128)right=128;
    if(bottom>128)bottom=128;
    for(int v=y;v<bottom;v++)
        for(int u=x;u<right;u++) p.px[v*128+u]=(U8)ink;
}
static void tile(Screen p,int x,int y,int w,int h,int ink) {
    box(p,x+4,y,w-8,h,ink); box(p,x+2,y+1,w-4,h-2,ink);
    box(p,x+1,y+2,w-2,h-4,ink); box(p,x,y+4,w,h-8,ink);
}
static int length(const char *t, int n) {
    int i=0;
    while(i<n && t[i])i++;
    return i;
}
static void printn(Screen p, int x,int y,const char *t,int n,int z,int ink) {
    for(int i=0;i<n && t[i];i++) {
        int g=0;
        while(alphabet[g] && alphabet[g]!=t[i])g++;
        if(alphabet[g]) {
            for(int r=0;r<7;r++) for(int b=0;b<5;b++)
                if(glyphs[g][r] & (16>>b)) box(p,x+b*z,y+r*z,z,z,ink);
        }
        x+=6*z;
    }
}
static void text(Screen p,int x,int y,const char *t,int z,int ink) {
    printn(p,x,y,t,22,z,ink);
}
static void center(Screen p,int mid,int y,const char *t,int z,int ink) {
    text(p,mid-(length(t,22)*6-1)*z/2,y,t,z,ink);
}
static void label(Screen p,int mid,int y,const char *t,int z,int ink) {
    printn(p,mid-(length(t,9)*6-1)*z/2,y,t,9,z,ink);
}
static void number(Screen p,int right,int y,int val,int z,int ink,int pct) {
    char buf[6] = {0};
    int n=0;
    if(val==UI_UNKNOWN || (pct && val>100)){buf[n++]='-';buf[n++]='-';}
    else {
        if(val>=100)buf[n++]=(char)('0'+val/100);
        if(val>=10)buf[n++]=(char)('0'+val/10%10);
        buf[n++]=(char)('0'+val%10);
    }
    if(pct)buf[n++]='%';
    text(p,right-(6*n-1)*z,y,buf,z,ink);
}

static const int icon_ink[4]={ACCENT, CORAL, GOLD, LILAC};
/* The icons are drawn in 16 x 14 units for both the grid and compact list. */
static void icon(Screen p,int x,int y,int a,int z,int focus) {
    int ink=focus ? DEEP : icon_ink[a], hi=WHITE;
    int inner=focus ? ACCENT : CARD;
#define R(X,Y,W,H,C) box(p,x+(X)*z,y+(Y)*z,(W)*z,(H)*z,C)
    if(a==RESOURCES) {
        R(1,1,14,10,ink); R(0,2,16,8,ink); R(1,2,14,7,inner);
        R(2,4,1,3,ink); R(4,6,2,2,ink); R(7,4,2,4,ink);
        R(10,3,2,5,ink); R(13,3,1,1,hi); R(6,11,4,1,ink); R(4,12,8,1,ink);
    } else if(a==MUSIC) {
        R(4,3,2,8,ink); R(6,2,5,3,ink); R(11,1,4,3,ink); R(13,3,2,7,ink);
        R(1,9,5,3,ink); R(0,10,5,2,ink); R(1,12,3,1,ink);
        R(10,8,5,3,ink); R(9,9,5,2,ink); R(10,11,3,1,ink);
        R(7,7,1,1,hi); R(8,6,1,1,hi); R(0,3,2,1,hi); R(1,2,1,3,hi);
    } else if(a==RADIO) {
        for(int k=0;k<7;k++) R(3+k,3-k/2,1,1,ink);
        R(1,4,14,9,ink); R(0,5,16,7,ink); R(2,5,12,2,inner); R(10,5,1,2,hi);
        for(int i=2;i<10;i+=2) R(i,8,1,4,inner);
        R(11,9,3,2,inner); R(12,8,1,4,inner); R(12,9,1,1,hi);
    } else {
        for(int k=0;k<3;k++){
            int v=2+4*k, u=k==0?4:(k==1?10:6);
            R(1,v,14,1,ink); R(u-1,v-1,4,3,ink); R(u,v,2,1,hi);
        }
    }
#undef R
}
static void home(Screen p,const UiState *s,const UiConfig *c,const UiData *d) {
    char time[6]={(char)('0'+d->hour/10),(char)('0'+d->hour%10),':',
                  (char)('0'+d->minute/10),(char)('0'+d->minute%10),0};
    box(p,5,8,2,3,ACCENT);box(p,8,6,2,5,ACCENT);box(p,11,4,2,7,ACCENT);
    text(p,18,4,"HOME",1,WHITE);
    text(p,94,4,time,1,SECONDARY);
    int n=count(c);
    for(int i=0;i<n;i++) {
        int a=app(c,i), focus=i==s->cursor, ink=focus ? DEEP : WHITE;
        int wide=c->list || n==1;
        int x=wide ? 3 : 3+62*(i%2);
        int y=wide ? 16+28*i : 16+56*(i/2);
        int w=wide ? 122 : 60, h=wide ? 25 : 53;
        if (!c->list && n<=2) { y=16; h=109; }
        if (!wide && n==3 && i==2) w=122;
        tile(p,x,y,w,h,focus?ACCENT:CARD);
        if(c->list) {
            icon(p,x+5,y+5,a,1,focus);
            printn(p,x+29,y+9,c->labels[a],9,1,ink);
            if(focus)text(p,x+108,y+9,">",1,DEEP);
        } else {
            int z=n==1 ? 4 : n==2 ? 3 : 2;
            icon(p,x+w/2-8*z,y+h/2-7*z-5,a,z,focus);
            label(p,x+w/2,y+h/2+7*z-1,c->labels[a],1,ink);
        }
    }
}

static void pc(Screen p,const UiData *d,int big) {
    static const char *const names[]={"CPU","RAM","GPU"};
    const int ink[]={ACCENT,SKY,LILAC};
    for(int i=0;i<3;i++) {
        int y=big ? 8+i*40 : 3+i*21;
        int v=d->usage[i], z=big?3:2;
        text(p,5,y+(big?4:3),names[i],big?2:1,ink[i]);
        number(p,123,y,v,z,WHITE,1);
        int bar=y+(big?26:16);
        int w=v<=100 ? (v*118+50)/100 : 0;
        box(p,5,bar,118,big?5:2,TRACK);
        box(p,5,bar,w,big?5:2,ink[i]);
        if(big)for(int j=1;j<10;j++)box(p,5+12*j,bar,1,5,BG);
    }
}
static void agents(Screen p,const UiData *d,int big) {
    static const char *const states[]={"NO DATA","IDLE","WORKING","WAITING","FINISHED","STOPPED","FAILED"};
    const int inks[]={SECONDARY,SECONDARY,ACCENT,GOLD,SKY,CORAL,CORAL};
    for(int i=0;i<2;i++){
        int y=(big?2:65)+i*(big?63:32);
        int a=d->activity[i]<=FAILED?d->activity[i]:0;
        tile(p,2,y,124,big?60:30,CARD);
        text(p,6,y+5,i?"CLAUDE":"CODEX",big?2:1,WHITE);
        text(p,6,y+(big?25:17),states[a],1,inks[a]);
        int five=d->limits[2*i][0]!='-' && d->limits[2*i][0]!=0;
        int week=d->limits[2*i+1][0]!='-' && d->limits[2*i+1][0]!=0;
        if (five!=week && !big) {
            const char *v=d->limits[2*i+week];
            int color=(v[0]=='0' || v[0]=='<') ? CORAL : WHITE;
            printn(p,122-(length(v,4)*6-1)*2,y+3,v,4,2,color);
            text(p,81,y+19,week?"7D LEFT":"5H LEFT",1,SECONDARY);
            continue;
        }
        for(int k=0;k<2;k++){
            const char *t=d->limits[2*i+k];
            int yy=y+5+k*12;
            int ink=(t[0]=='-' ? SECONDARY : t[0]=='0' || t[0]=='<' ? CORAL : WHITE);
            if(big){
                text(p,6+k*61,y+36,k?"7D":"5H",1,SECONDARY);
                printn(p,61+k*61-(length(t,4)*6-1)*2,y+44,t,4,2,ink);
            }else{
                text(p,67,yy,k?"7D":"5H",1,SECONDARY);
                printn(p,122-(length(t,5)*6-1),yy,t,5,1,ink);
            }
        }
    }
}
static void settings(Screen p,const UiState *s,const UiConfig *c) {
    static const char *const themes[]={"MINT","SUNSET","GLACIER","ORCHID","CITRUS"};
    static const char *const views[]={"BOTH","PC","AGENTS"};
    static const char *const names[]={"THEME","MENU","STATS"};
    const char *values[]={themes[c->theme%UI_THEME_COUNT],c->list?"LIST":"GRID",views[c->view%3]};
    label(p,64,5,c->labels[SETTINGS],2,LILAC);
    for(int i=0;i<3;i++){
        int selected=s->option==i, y=26+28*i;
        tile(p,4,y,120,25,selected?ACCENT:CARD);
        text(p,10,y+9,names[i],1,selected?DEEP:SECONDARY);
        text(p,118-(length(values[i],9)*6-1),y+9,values[i],1,selected?DEEP:WHITE);
    }
    center(p,64,116,"OPEN TO CHANGE",1,SECONDARY);
}
static void audio(Screen p,int a,const UiConfig *c,const UiData *d) {
    label(p,64,5,c->labels[a],2,icon_ink[a]);
    icon(p,40,24,a,3,0);
    if(a==MUSIC) {
        center(p,64,73,d->source==7?"USB AUDIO":d->source==0?"BLUETOOTH":
               d->source==1?"FM RADIO":d->source==3?"TF CARD":"NO SOURCE",1,WHITE);
        center(p,49,90,"VOLUME",1,SECONDARY);
        number(p,99,87,d->volume,2,WHITE,0);
    } else if(d->controls==CONTROL_ADAPTER) {
        center(p,64,73,"FM NEEDS THE",1,WHITE);
        center(p,64,88,"FACTORY CONTROLS",1,SECONDARY);
    } else {
        center(p,64,73,"SELECT FM ON",1,WHITE);
        center(p,64,88,"THE SPEAKER",1,SECONDARY);
    }
    tile(p,5,106,118,19,icon_ink[a]);
    const char *hint=
                     d->controls==CONTROL_ADAPTER?"CLICK FOR HOME":"RELEASE DISPLAY";
    center(p,64,112,hint,1,DEEP);
}
void ui_draw(U8 *pixels,const UiState *s,const UiConfig *c,const UiData *d) {
    Screen p={pixels};
    box(p,0,0,128,128,BG);
    int a=app(c,s->cursor);
    if(!s->opened)home(p,s,c,d);
    else if(a==RESOURCES) {
        if(c->view!=2)pc(p,d,c->view==1);
        if(c->view!=1)agents(p,d,c->view==2);
    } else if(a==SETTINGS)settings(p,s,c);
    else audio(p,a,c,d);
}
