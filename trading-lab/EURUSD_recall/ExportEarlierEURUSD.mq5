#property strict
#property version "1.00"
#property description "Earlier EURUSD M15 and H1 bid bars for local research on XMGlobal-MT5 5 demo."

// Broker clock, inclusive start and exclusive end. November 2022 overlaps
// the frozen study so the offline reader can check both series independently.
const datetime FROM_DATE = D'2021.01.01 00:00';
const datetime TO_DATE   = D'2022.12.01 00:00';
const string SERVER = "XMGlobal-MT5 5";

bool ContextOK()
{
   long mode = -1;
   ResetLastError();
   return !IsStopped() && TerminalInfoInteger(TERMINAL_CONNECTED) &&
          AccountInfoString(ACCOUNT_SERVER)==SERVER &&
          AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO &&
          _Symbol=="EURUSD" && _Period==PERIOD_M15 && _Digits==5 && _Point==0.00001 &&
          SymbolInfoInteger(_Symbol,SYMBOL_CHART_MODE,mode) && mode==SYMBOL_CHART_MODE_BID &&
          TimeCurrent()>=TO_DATE && GetLastError()==0;
}

string Label(const datetime t)
{
   string ts=TimeToString(t,TIME_DATE|TIME_MINUTES);
   StringReplace(ts,".","-");
   return ts;
}

bool Unused(const string name)
{
   return !FileIsExist(name) && !FileIsExist(name+".partial");
}

int OpenNew(const string name)
{
   string temp=name+".partial";
   if(!Unused(name)) return INVALID_HANDLE;
   // Read/write avoids truncating a file created between the guard and open.
   ResetLastError();
   int f=FileOpen(temp,FILE_READ|FILE_WRITE|FILE_TXT|FILE_ANSI,0,CP_UTF8);
   if(f==INVALID_HANDLE) return INVALID_HANDLE;
   if(FileSize(f)==0 && GetLastError()==0) return f;
   FileClose(f);
   return INVALID_HANDLE;
}

bool WriteLine(const int f,const string line)
{
   string text=line+"\r\n";
   ResetLastError();
   uint written=FileWriteString(f,text);
   return written==(uint)StringLen(text) && GetLastError()==0;
}

bool Finish(const int f,const string name,const bool ok)
{
   ResetLastError();
   FileFlush(f);
   int err=GetLastError();
   FileClose(f);
   return ok && err==0 && GetLastError()==0 && ContextOK() &&
          FileMove(name+".partial",0,name,0);
}

bool ValidPrice(const double price)
{
   return MathIsValidNumber(price) && price>0 &&
          MathAbs(price-NormalizeDouble(price,5))<1e-12;
}

bool WriteMonth(const int f,const ENUM_TIMEFRAMES tf,const datetime start,
                const datetime end,int &total)
{
   MqlRates bars[];
   const int step=PeriodSeconds(tf);
   if(!ContextOK() || end<=start || step<=0) return false;
   ResetLastError();
   int count=CopyRates(_Symbol,tf,start,(datetime)(end-1),bars);
   int err=GetLastError();
   // A positive count can still be a partial response.
   if(err!=0 || count<=0 || ArraySize(bars)!=count || count>(end-start)/step)
   {
      PrintFormat("Incomplete %s request, count %d, error %d",EnumToString(tf),count,err);
      return false;
   }
   ResetLastError();
   int expected=Bars(_Symbol,tf,start,(datetime)(end-1));
   if(GetLastError()!=0 || expected!=count ||
      !SeriesInfoInteger(_Symbol,tf,SERIES_SYNCHRONIZED) || GetLastError()!=0 ||
      !ContextOK()) return false;

   datetime previous=0;
   for(int i=0;i<count;i++)
   {
      MqlRates b=bars[i];
      if(IsStopped() || b.time<start || b.time>=end || b.time<=previous || b.time%step!=0 ||
         !ValidPrice(b.open) || !ValidPrice(b.high) || !ValidPrice(b.low) || !ValidPrice(b.close) ||
         b.low>MathMin(b.open,b.close) || b.high<MathMax(b.open,b.close) ||
         b.tick_volume<=0 || b.spread<0) return false;
      string line=Label(b.time)+","+DoubleToString(b.open,5)+","+DoubleToString(b.high,5)+","+
                  DoubleToString(b.low,5)+","+DoubleToString(b.close,5)+","+
                  IntegerToString(b.tick_volume)+","+IntegerToString(b.spread)+",0.00001,5,"+SERVER;
      if(!WriteLine(f,line)) return false;
      previous=b.time;
   }
   total+=count;
   return ContextOK();
}

bool ExportBars(const string name,const ENUM_TIMEFRAMES tf,int &total)
{
   if(!ContextOK()) return false;
   int f=OpenNew(name);
   if(f==INVALID_HANDLE) return false;
   bool ok=WriteLine(f,"time,open,high,low,close,tick_volume,spread_points,point,digits,server");
   datetime start=FROM_DATE;
   while(ok && start<TO_DATE)
   {
      MqlDateTime parts;
      if(!TimeToStruct(start,parts)) break;
      parts.mon++;
      if(parts.mon>12) { parts.mon=1; parts.year++; }
      datetime end=StructToTime(parts);
      if(end<=start || end>TO_DATE) break;
      ok=WriteMonth(f,tf,start,end,total);
      if(!ok) Print("Stopped in ",EnumToString(tf)," month ",Label(start));
      start=end;
   }
   return Finish(f,name,ok && start==TO_DATE && total>0);
}

// Publish this marker last. Independent calendar and overlap checks still
// apply even when the terminal confirms every requested monthly count.
bool Manifest(const string name,const int m15,const int h1)
{
   if(!ContextOK()) return false;
   int f=OpenNew(name);
   if(f==INVALID_HANDLE) return false;
   bool ok=WriteLine(f,"status,symbol,server,from_inclusive,to_exclusive,m15_rows,h1_rows") &&
           WriteLine(f,"complete,EURUSD,"+SERVER+","+Label(FROM_DATE)+","+Label(TO_DATE)+","+
                     IntegerToString(m15)+","+IntegerToString(h1));
   return Finish(f,name,ok);
}

void OnStart()
{
   if(!ContextOK())
   {
      Print("Use a separate EURUSD M15 bid chart on the connected XMGlobal-MT5 5 demo.");
      return;
   }
   string prefix="EURUSDEarlier_"+IntegerToString((long)TimeLocal())+"_"+
                 IntegerToString((long)GetTickCount64())+"_";
   // An old manifest must never identify newly written data.
   if(!Unused(prefix+"manifest.csv") || !Unused(prefix+"M15.csv") || !Unused(prefix+"H1.csv"))
   {
      Print("Earlier history filename collision. Retry in a moment.");
      return;
   }
   int m15=0,h1=0;
   if(!ExportBars(prefix+"M15.csv",PERIOD_M15,m15) ||
      !ExportBars(prefix+"H1.csv",PERIOD_H1,h1) ||
      !Manifest(prefix+"manifest.csv",m15,h1))
   {
      Print("Earlier history export incomplete. Ignore files with prefix ",prefix);
      return;
   }
   Print("Earlier history ready for offline checks in MQL5/Files/",prefix,"manifest.csv");
}
