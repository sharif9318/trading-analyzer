#property copyright "Trading Analyzer"
#property version   "1.000"
#property strict
#property script_show_inputs

// Small read-only market-data capture. No order, WebRequest, or database call.
// One local JSON file is written under this terminal's MQL5/Files directory.
input int ClosedBarShift = 1;
input int WindowSeconds = 30;

const string CAPTURE_SERVER = "XMGlobal-MT5 5";
const string CAPTURE_SYMBOL = "GOLD";
const int MAX_RETURNED_TICKS = 25000;

bool WritePart(const int handle, const string part)
  {
   return((int)FileWriteString(handle, part) == StringLen(part));
  }

void OnStart()
  {
   if(!TerminalInfoInteger(TERMINAL_CONNECTED) ||
      AccountInfoString(ACCOUNT_SERVER) != CAPTURE_SERVER ||
      AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
     {
      Print("RAW_CAPTURE STOPPED: connect the XMGlobal-MT5 5 demo account.");
      return;
     }
   if(ClosedBarShift < 1 || ClosedBarShift > 10 || WindowSeconds < 1 || WindowSeconds > 300)
     {
      Print("RAW_CAPTURE STOPPED: invalid bounded window settings.");
      return;
     }
   if(!SymbolSelect(CAPTURE_SYMBOL, true))
     {
      PrintFormat("RAW_CAPTURE STOPPED: GOLD is unavailable, error=%d", GetLastError());
      return;
     }

   long chart_mode = -1;
   long symbol_digits = -1;
   ResetLastError();
   if(!SymbolInfoInteger(CAPTURE_SYMBOL, SYMBOL_CHART_MODE, chart_mode) ||
      !SymbolInfoInteger(CAPTURE_SYMBOL, SYMBOL_DIGITS, symbol_digits) ||
      (chart_mode != SYMBOL_CHART_MODE_BID && chart_mode != SYMBOL_CHART_MODE_LAST) ||
      symbol_digits < 0 || symbol_digits > 10)
     {
      PrintFormat("RAW_CAPTURE STOPPED: symbol properties unavailable, error=%d", GetLastError());
      return;
     }

   MqlRates bars[];
   ResetLastError();
   int bars_copied = CopyRates(CAPTURE_SYMBOL, PERIOD_M15, ClosedBarShift, 1, bars);
   int bars_error = GetLastError();
   if(bars_copied != 1 || bars_error != 0)
     {
      PrintFormat("RAW_CAPTURE STOPPED: closed candle unavailable, copied=%d error=%d", bars_copied, bars_error);
      return;
     }
   if((long)bars[0].time < 946684800 || (long)bars[0].time > 4102444800 ||
      !MathIsValidNumber(bars[0].open) || bars[0].open <= 0)
     {
      Print("RAW_CAPTURE STOPPED: closed candle has invalid time or price.");
      return;
     }

   long from_msc = (long)bars[0].time * 1000;
   long through_msc = from_msc + (long)WindowSeconds * 1000 - 1;
   MqlTick ticks[];
   ResetLastError();
   int copied = CopyTicksRange(CAPTURE_SYMBOL, ticks, COPY_TICKS_INFO, (ulong)from_msc, (ulong)through_msc);
   int copy_error = GetLastError();
   if(copied < 0 || copy_error != 0 || copied > MAX_RETURNED_TICKS)
     {
      PrintFormat("RAW_CAPTURE STOPPED: incomplete or oversized tick response, copied=%d error=%d", copied, copy_error);
      return;
     }

   long previous_msc = -1;
   int equal_msc_pairs = 0;
   int replay_ineligible_quotes = 0;
   for(int i = 0; i < copied; i++)
     {
      if(ticks[i].time_msc < from_msc || ticks[i].time_msc > through_msc ||
         ticks[i].time_msc < previous_msc ||
         !MathIsValidNumber(ticks[i].bid) || !MathIsValidNumber(ticks[i].ask))
        {
         Print("RAW_CAPTURE STOPPED: invalid ordering, time, or non-finite price.");
         return;
        }
      if(ticks[i].time_msc == previous_msc)
         equal_msc_pairs++;
      if(ticks[i].bid <= 0 || ticks[i].ask <= ticks[i].bid)
         replay_ineligible_quotes++;
      previous_msc = ticks[i].time_msc;
     }

   string base = StringFormat("gold-quote-window-%I64d-%I64d-%I64u-%I64d",
                              (long)bars[0].time, (long)TimeLocal(), GetTickCount64(), ChartID());
   string final_name = base + ".json";
   string partial_name = base + ".partial";
   if(FileIsExist(final_name) || FileIsExist(partial_name))
     {
      Print("RAW_CAPTURE STOPPED: output filename already exists; nothing overwritten.");
      return;
     }
   ResetLastError();
   int handle = FileOpen(partial_name, FILE_WRITE | FILE_TXT | FILE_ANSI, 0, CP_UTF8);
   if(handle == INVALID_HANDLE)
     {
      PrintFormat("RAW_CAPTURE STOPPED: could not create output, error=%d", GetLastError());
      return;
     }

   int precision = (int)symbol_digits;
   if(precision < 8)
      precision = 8;
   string basis = chart_mode == SYMBOL_CHART_MODE_BID ? "bid" : "last";
   string header = StringFormat(
      "{\"format\":\"mt5-raw-quote-window-v1\",\"request\":{\"source\":\"XM-MT5\","
      "\"server\":\"XMGlobal-MT5 5\",\"symbol\":\"GOLD\",\"recordsKind\":\"raw-quote-updates\","
      "\"copyMode\":\"COPY_TICKS_INFO\",\"error\":%d,\"fromMs\":%I64d,\"throughMs\":%I64d},"
      "\"metadata\":{\"barOpenMs\":%I64d,\"barOpenPrice\":%s,\"chartPriceBasis\":\"%s\","
      "\"tickCount\":%d,\"sameTimestampPairs\":%d,\"replayIneligibleQuotes\":%d},\"ticks\":[",
      copy_error, from_msc, through_msc, from_msc, DoubleToString(bars[0].open, precision),
      basis, copied, equal_msc_pairs, replay_ineligible_quotes
   );
   bool ok = WritePart(handle, header);
   for(int i = 0; i < copied && ok; i++)
     {
      string item = StringFormat("%s{\"timeMs\":%I64d,\"bid\":%s,\"ask\":%s,\"flags\":%u}",
         i == 0 ? "" : ",", ticks[i].time_msc,
         DoubleToString(ticks[i].bid, precision), DoubleToString(ticks[i].ask, precision), ticks[i].flags);
      ok = WritePart(handle, item);
     }
   if(ok)
      ok = WritePart(handle, "]}");
   FileClose(handle);
   if(!ok)
     {
      PrintFormat("RAW_CAPTURE STOPPED: write incomplete; partial file remains: %s", partial_name);
      return;
     }
   ResetLastError();
   if(!FileMove(partial_name, 0, final_name, 0))
     {
      PrintFormat("RAW_CAPTURE STOPPED: could not finalize; partial file remains: %s error=%d", partial_name, GetLastError());
      return;
     }
   PrintFormat("RAW_CAPTURE COMPLETE file=%s ticks=%d same_millisecond_pairs=%d replay_ineligible_quotes=%d", final_name, copied, equal_msc_pairs, replay_ineligible_quotes);
   Print("RAW_CAPTURE NOTE: error-free response does not prove complete broker history or executable fills.");
  }
