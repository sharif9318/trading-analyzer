#property copyright "Trading Analyzer"
#property version   "1.000"
#property strict
#property script_show_inputs

// Exploratory data capture only. No orders, WebRequest, or database writes.
// Stores 20 contiguous closed M15 quote windows as one local JSON file.
input long CandidateBarOpenSeconds = 1796048100;

const string CAPTURE_SERVER = "XMGlobal-MT5 5";
const string CAPTURE_SYMBOL = "GOLD";
const int BARS = 20;
const int MAX_TICKS_PER_BAR = 25000;
const int MAX_TOTAL_TICKS = 250000;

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
      Print("RAW_HORIZON STOPPED: connect the XMGlobal-MT5 5 demo account.");
      return;
     }
   long server_now = (long)TimeTradeServer();
   long duration_seconds = (long)BARS * 900;
   if(server_now < 946684800 || CandidateBarOpenSeconds < server_now - 604800 ||
      CandidateBarOpenSeconds > server_now - duration_seconds || CandidateBarOpenSeconds % 900 != 0)
     {
      Print("RAW_HORIZON STOPPED: candidate must be a closed M15 bar within the past seven days, with 20 closed bars available.");
      return;
     }
   if(!SymbolSelect(CAPTURE_SYMBOL, true))
     {
      PrintFormat("RAW_HORIZON STOPPED: GOLD unavailable, error=%d", GetLastError());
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
      PrintFormat("RAW_HORIZON STOPPED: symbol properties unavailable, error=%d", GetLastError());
      return;
     }

   MqlRates bars[];
   ResetLastError();
   int bars_copied = CopyRates(CAPTURE_SYMBOL, PERIOD_M15, (datetime)CandidateBarOpenSeconds,
                               (datetime)(CandidateBarOpenSeconds + (BARS - 1) * 900), bars);
   int bars_error = GetLastError();
   if(bars_copied != BARS || bars_error != 0)
     {
      PrintFormat("RAW_HORIZON STOPPED: closed candles incomplete, copied=%d error=%d", bars_copied, bars_error);
      return;
     }
   for(int bar = 0; bar < BARS; bar++)
     {
      if((long)bars[bar].time != CandidateBarOpenSeconds + (long)bar * 900 ||
         !MathIsValidNumber(bars[bar].open) || bars[bar].open <= 0)
        {
         Print("RAW_HORIZON STOPPED: closed candles contain a gap or invalid open.");
         return;
        }
     }

   long from_msc = CandidateBarOpenSeconds * 1000;
   long through_msc = from_msc + duration_seconds * 1000 - 1;
   string base = StringFormat("gold-quote-horizon-%I64d-%I64d-%I64u-%I64d",
                              CandidateBarOpenSeconds, (long)TimeLocal(), GetTickCount64(), ChartID());
   string final_name = base + ".json";
   string partial_name = base + ".partial";
   if(FileIsExist(final_name) || FileIsExist(partial_name))
     {
      Print("RAW_HORIZON STOPPED: output filename exists; nothing overwritten.");
      return;
     }
   ResetLastError();
   int handle = FileOpen(partial_name, FILE_WRITE | FILE_TXT | FILE_ANSI, 0, CP_UTF8);
   if(handle == INVALID_HANDLE)
     {
      PrintFormat("RAW_HORIZON STOPPED: could not create output, error=%d", GetLastError());
      return;
     }
   int precision = (int)symbol_digits;
   if(precision < 8)
      precision = 8;
   string basis = chart_mode == SYMBOL_CHART_MODE_BID ? "bid" : "last";
   string header = StringFormat(
      "{\"format\":\"mt5-raw-quote-horizon-v1\",\"request\":{\"source\":\"XM-MT5\","
      "\"server\":\"XMGlobal-MT5 5\",\"symbol\":\"GOLD\",\"recordsKind\":\"raw-quote-updates\","
      "\"copyMode\":\"COPY_TICKS_INFO\",\"error\":0,\"fromMs\":%I64d,\"throughMs\":%I64d},"
      "\"metadata\":{\"barOpenMs\":%I64d,\"barOpenPrice\":%s,\"chartPriceBasis\":\"%s\","
      "\"barCount\":%d,\"barOpenLabelsMs\":[",
      from_msc, through_msc, from_msc, DoubleToString(bars[0].open, precision), basis, BARS
   );
   bool ok = WritePart(handle, header);
   for(int bar = 0; bar < BARS && ok; bar++)
      ok = WritePart(handle, StringFormat("%s%I64d", bar == 0 ? "" : ",", (long)bars[bar].time * 1000));
   if(ok)
      ok = WritePart(handle, "]},\"chunks\":[");

   long previous_msc = -1;
   int total_ticks = 0;
   int equal_msc_pairs = 0;
   int replay_ineligible_quotes = 0;
   for(int bar = 0; bar < BARS && ok; bar++)
     {
      long chunk_from = from_msc + (long)bar * 900000;
      long chunk_through = chunk_from + 900000 - 1;
      MqlTick ticks[];
      ResetLastError();
      int copied = CopyTicksRange(CAPTURE_SYMBOL, ticks, COPY_TICKS_INFO, (ulong)chunk_from, (ulong)chunk_through);
      int copy_error = GetLastError();
      if(copied <= 0 || copy_error != 0 || copied > MAX_TICKS_PER_BAR || copied > MAX_TOTAL_TICKS - total_ticks)
        {
         PrintFormat("RAW_HORIZON STOPPED: chunk=%d incomplete or oversized, copied=%d error=%d", bar + 1, copied, copy_error);
         ok = false;
         break;
        }

      for(int i = 0; i < copied; i++)
        {
         if(ticks[i].time_msc < chunk_from || ticks[i].time_msc > chunk_through ||
            ticks[i].time_msc < previous_msc ||
            !MathIsValidNumber(ticks[i].bid) || !MathIsValidNumber(ticks[i].ask))
           {
            PrintFormat("RAW_HORIZON STOPPED: invalid quote or ordering in chunk=%d", bar + 1);
            ok = false;
            break;
           }
         if(ticks[i].time_msc == previous_msc)
            equal_msc_pairs++;
         if(ticks[i].bid <= 0 || ticks[i].ask <= ticks[i].bid)
            replay_ineligible_quotes++;
         previous_msc = ticks[i].time_msc;
        }
      if(!ok)
         break;

      ok = WritePart(handle, StringFormat("%s{\"fromMs\":%I64d,\"throughMs\":%I64d,\"copyError\":%d,\"tickCount\":%d,\"ticks\":[",
                                         bar == 0 ? "" : ",", chunk_from, chunk_through, copy_error, copied));
      for(int i = 0; i < copied && ok; i++)
        {
         string item = StringFormat("%s{\"timeMs\":%I64d,\"bid\":%s,\"ask\":%s,\"flags\":%u}",
            i == 0 ? "" : ",", ticks[i].time_msc,
            DoubleToString(ticks[i].bid, precision), DoubleToString(ticks[i].ask, precision), ticks[i].flags);
         ok = WritePart(handle, item);
        }
      if(ok)
         ok = WritePart(handle, "]}");
      total_ticks += copied;
      if(ok)
         PrintFormat("RAW_HORIZON progress=%d/%d ticks=%d", bar + 1, BARS, total_ticks);
     }
   if(ok)
      ok = WritePart(handle, StringFormat("],\"summary\":{\"tickCount\":%d,\"sameTimestampPairs\":%d,\"replayIneligibleQuotes\":%d}}",
                                         total_ticks, equal_msc_pairs, replay_ineligible_quotes));
   FileClose(handle);
   if(!ok)
     {
      PrintFormat("RAW_HORIZON STOPPED: partial file remains: %s", partial_name);
      return;
     }
   ResetLastError();
   if(!FileMove(partial_name, 0, final_name, 0))
     {
      PrintFormat("RAW_HORIZON STOPPED: could not finalize; partial file remains: %s error=%d", partial_name, GetLastError());
      return;
     }
   PrintFormat("RAW_HORIZON COMPLETE file=%s bars=%d ticks=%d same_millisecond_pairs=%d replay_ineligible_quotes=%d",
               final_name, BARS, total_ticks, equal_msc_pairs, replay_ineligible_quotes);
   Print("RAW_HORIZON NOTE: error-free responses do not prove complete history or executable fills.");
  }
