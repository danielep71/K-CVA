Attribute VB_Name = "TEST_BACVALookups"
'==============================================================================
' MODULE: TEST_BACVALookups
'------------------------------------------------------------------------------
' PURPOSE
'   Evidence for #223, which changed how CORE_BACVA.Calculate looks up and
'   checks identifiers. The same inputs, run through the core before and
'   after the change, must give the same results and the same errors; this
'   module records both exactly, times a large generated case, and compares
'   the text keys of Scripting.Dictionary with StrComp in text mode.
'
' PUBLIC SURFACE
'   SaveLookupEvidence records the results and the timing of the core it is
'   built with. SaveTextCompareEvidence records the comparison of the two
'   text comparisons. tools/Compare-KCVA-BACVALookups.ps1 calls both.
'   Option Private Module keeps them out of the workbook's external surface.
'
' DEPENDENCIES
'   CORE_BACVA.Calculate; VBA file output; a late-bound Scripting.Dictionary.
'   Nothing else, so that a workbook holding only CORE_BACVA and this module
'   can run it against the core of an earlier commit.
'
' STATE OWNERSHIP
'   None: local variables only. Writes only the files named by its callers.
'
' ERROR POLICY
'   An error raised by Calculate for a case is that case's recorded outcome,
'   not a failure of the run. A file error closes the file and propagates.
'   A repetition count below 1 raises ERR_LOOKUP_USAGE.
'
' RESULTS FORMAT
'   One line per record, in a fixed order. "CASE <name>" opens each case;
'   then "ERROR <number> <source> <description>", or the returned array one
'   element per line as "<position>=<type>:<value>". A Double is written as
'   the hexadecimal of its 8 bytes and a String with every character outside
'   printable ASCII escaped, so two equal files mean bit-identical results.
'
' USAGE
'   powershell -NoProfile -ExecutionPolicy Bypass -File
'   tools\Compare-KCVA-BACVALookups.ps1 -Before <commit> (tests/README.md).
'
' UPDATED
'   2026-11-29
'
' AUTHOR
'   Daniele Penza
'==============================================================================

'------------------------------------------------------------------------------
' MODULE SETTINGS
'------------------------------------------------------------------------------
    'Require explicit declarations; keep the tests inside the project.
    Option Explicit
    Option Private Module

'------------------------------------------------------------------------------
' MODULE TYPES
'------------------------------------------------------------------------------
    'Two views of the same 8 bytes, copied with LSet to write a Double exactly.
        Private Type DoubleValue
            Value As Double                 'The number
        End Type
        Private Type DoubleBytes
            Bytes(0 To 7) As Byte           'Its IEEE 754 bytes, low byte first
        End Type

'------------------------------------------------------------------------------
' MODULE CONSTANTS
'------------------------------------------------------------------------------
    'Size of the generated case: the example size of #223.
        Private Const LARGE_COUNTERPARTIES    As Long = 1000
        Private Const LARGE_NETTING_SETS      As Long = 10000
        Private Const LARGE_HEDGES            As Long = 2000
        Private Const LARGE_INDICES           As Long = 100
        Private Const LARGE_PER_INDEX         As Long = 10
    'Misuse of the entry points, test-only.
        Private Const ERR_LOOKUP_USAGE        As Long = vbObjectError + 4088   'Invalid argument


'
'------------------------------------------------------------------------------
'
'                                 ENTRY POINTS
'
'------------------------------------------------------------------------------
'

Public Sub SaveLookupEvidence( _
    ByVal Folder As String, _
    ByVal Label As String, _
    ByVal Repetitions As Long)
'
'==============================================================================
'                              SaveLookupEvidence
'------------------------------------------------------------------------------
' PURPOSE
'   Record every case's outcome in bacva-<Label>-results.txt, then time the
'   large generated case Repetitions times in bacva-<Label>-timing.txt.
'
' INPUTS
'   Folder: an existing folder, without a trailing backslash.
'   Label: a short name for the core under test, such as before or after;
'   it names the files and is written to the timing file only.
'   Repetitions: the number of timed runs of the large case, at least 1.
'
' ERROR POLICY
'   Case errors are recorded, not raised. A file error propagates; a
'   Repetitions below 1 raises ERR_LOOKUP_USAGE.
'
' UPDATED
'   2026-11-29
'==============================================================================
'

'------------------------------------------------------------------------------
' DECLARE
'------------------------------------------------------------------------------
    Dim FileNumber     As Integer    'Handle of the open file
    Dim CP             As Variant    'Counterparty table of the large case
    Dim NS             As Variant    'Netting-set table of the large case
    Dim SN             As Variant    'Single-name hedge table of the large case
    Dim IX             As Variant    'Index table of the large case
    Dim IC             As Variant    'Index constituent table of the large case
    Dim Result         As Variant    'Return value of a timed run
    Dim RunNumber      As Long       'Timed run counter
    Dim StartTime      As Double     'Timer at the start of a run
    Dim Elapsed        As Double     'Seconds taken by a run

'------------------------------------------------------------------------------
' VALIDATE INPUTS
'------------------------------------------------------------------------------
    'Refuse a run that would time nothing
        If Repetitions < 1 Then
            Err.Raise ERR_LOOKUP_USAGE, "TEST_BACVALookups.SaveLookupEvidence", _
                "Repetitions must be at least 1."
        End If

'------------------------------------------------------------------------------
' RECORD THE RESULTS
'------------------------------------------------------------------------------
    'Write the small cases, then the large case, in one results file
        BuildLargeCase CP, NS, SN, IX, IC
        FileNumber = FreeFile
        Open Folder & "\bacva-" & Label & "-results.txt" For Output As #FileNumber
        On Error GoTo FileFailed
        RecordSmallCases FileNumber
        RecordCase FileNumber, "LARGE", CP, NS, SN, IX, IC
        Close #FileNumber
        On Error GoTo 0

'------------------------------------------------------------------------------
' TIME THE LARGE CASE
'------------------------------------------------------------------------------
    'Record the case size, then each run's seconds
        FileNumber = FreeFile
        Open Folder & "\bacva-" & Label & "-timing.txt" For Output As #FileNumber
        On Error GoTo FileFailed
        Print #FileNumber, "label=" & Label
        Print #FileNumber, "counterparties=" & CStr(LARGE_COUNTERPARTIES)
        Print #FileNumber, "netting_sets=" & CStr(LARGE_NETTING_SETS)
        Print #FileNumber, "single_name_hedges=" & CStr(LARGE_HEDGES)
        Print #FileNumber, "indices=" & CStr(LARGE_INDICES)
        Print #FileNumber, "index_constituents=" & CStr(LARGE_INDICES * LARGE_PER_INDEX)
        Print #FileNumber, "repetitions=" & CStr(Repetitions)
        For RunNumber = 1 To Repetitions
            StartTime = Timer
            Result = CORE_BACVA.Calculate(CP, NS, SN, IX, IC)
            Elapsed = Timer - StartTime
            'Timer restarts at midnight
            If Elapsed < 0 Then Elapsed = Elapsed + 86400#
            Print #FileNumber, "run=" & CStr(RunNumber) & "; seconds=" & Trim$(Str$(Round(Elapsed, 3)))
        Next RunNumber
        Close #FileNumber
        Exit Sub

'------------------------------------------------------------------------------
' HANDLE A FILE ERROR
'------------------------------------------------------------------------------
FileFailed:
        CloseAndRaise FileNumber

End Sub


Public Sub SaveTextCompareEvidence( _
    ByVal Folder As String)
'
'==============================================================================
'                            SaveTextCompareEvidence
'------------------------------------------------------------------------------
' PURPOSE
'   For each pair of identifiers, record whether StrComp in text mode finds
'   them equal and whether a text-mode Scripting.Dictionary does, in
'   bacva-textcompare.txt, and count the pairs where the two differ.
'
' INPUTS
'   Folder: an existing folder, without a trailing backslash.
'
' ERROR POLICY
'   A file error propagates after the file is closed.
'
' UPDATED
'   2026-11-29
'==============================================================================
'

'------------------------------------------------------------------------------
' DECLARE
'------------------------------------------------------------------------------
    Dim FileNumber     As Integer    'Handle of the open file
    Dim Pairs          As Variant    'Array of two-element arrays
    Dim Pair           As Variant    'One pair of identifiers
    Dim Keys           As Object     'Text-mode dictionary holding the first one
    Dim ByStrComp      As Boolean    'StrComp finds the two equal
    Dim ByDictionary   As Boolean    'The dictionary finds the two equal
    Dim Differences    As Long       'Pairs where the two disagree

'------------------------------------------------------------------------------
' COMPARE AND RECORD
'------------------------------------------------------------------------------
    'Compare each pair both ways and write one line per pair
        Pairs = TextComparePairs()
        FileNumber = FreeFile
        Open Folder & "\bacva-textcompare.txt" For Output As #FileNumber
        On Error GoTo FileFailed
        For Each Pair In Pairs
            ByStrComp = (StrComp(Pair(0), Pair(1), vbTextCompare) = 0)
            Set Keys = CreateObject("Scripting.Dictionary")
            Keys.CompareMode = vbTextCompare
            Keys.Add Pair(0), True
            ByDictionary = Keys.Exists(Pair(1))
            If ByStrComp <> ByDictionary Then Differences = Differences + 1
            Print #FileNumber, IIf(ByStrComp = ByDictionary, "AGREE", "DIFFER") & _
                "; strcomp_equal=" & IIf(ByStrComp, "yes", "no") & "; dictionary_equal=" & _
                IIf(ByDictionary, "yes", "no") & "; a=" & Escaped(CStr(Pair(0))) & "; b=" & _
                Escaped(CStr(Pair(1)))
        Next Pair
        Print #FileNumber, "differences=" & CStr(Differences)
        Close #FileNumber
        Set Keys = Nothing
        Exit Sub

'------------------------------------------------------------------------------
' HANDLE A FILE ERROR
'------------------------------------------------------------------------------
FileFailed:
        CloseAndRaise FileNumber

End Sub


'
'------------------------------------------------------------------------------
'
'                                    CASES
'
'------------------------------------------------------------------------------
'

Private Sub RecordSmallCases( _
    ByVal FileNumber As Integer)
'
'==============================================================================
'                               RecordSmallCases
'------------------------------------------------------------------------------
' PURPOSE
'   Record the inputs of TEST_Prototype.RunPrototypeTests (PROTOTYPE_<row>,
'   the TestCatalogue row) and the identifier cases of #223: case and space
'   differences, duplicates in the first and last row, the first of several
'   errors, unknown references and repeated index constituents.
'
' UPDATED
'   2026-11-29
'==============================================================================
'

'------------------------------------------------------------------------------
' DECLARE
'------------------------------------------------------------------------------
    Dim CP       As Variant    'Two counterparties
    Dim NS       As Variant    'Two netting sets
    Dim SN       As Variant    'One single-name hedge
    Dim IX       As Variant    'One index
    Dim IC       As Variant    'Its two constituents
    Dim OneCP    As Variant    'One counterparty
    Dim OneNS    As Variant    'One netting set
    Dim Bad      As Variant    'A table changed for one case
    Dim None     As Variant    'An empty table

'------------------------------------------------------------------------------
' PROTOTYPE CASES
'------------------------------------------------------------------------------
    'The inputs of TEST_Prototype, row by row
        CP = Rows(Array("BANK", "Bank A", "FIN", "CQS1_3"), Array("TECH", "Technology B", "TECH", "CQS1_3"))
        NS = Rows(Array("NS1", "BANK", 10000000#, 3#, "N", "Y"), Array("NS2", "TECH", 5000000#, 2#, "Y", "Y"))
        OneCP = Rows(Array("BANK", "Bank A", "FIN", "CQS1_3"))
        OneNS = Rows(Array("NS1", "BANK", 10000000#, 3#, "N", "Y"))
        SN = Rows(Array("H1", "BANK", "FIN", "CQS1_3", 3#, 2000000#, "DIRECT", "Y"))
        IX = Rows(Array("IDX1", 4#, 1000000#, "Y"))
        IC = Rows(Array("IDX1", "NAME1", "FIN", "CQS1_3", 0.6), Array("IDX1", "NAME2", "TECH", "CQS1_3", 0.4))
        RecordCase FileNumber, "PROTOTYPE_07", OneCP, OneNS, None, None, None
        RecordCase FileNumber, "PROTOTYPE_08", CP, NS, None, None, None
        RecordCase FileNumber, "PROTOTYPE_09", CP, NS, SN, None, None
        SN(1, 7) = "RELATED"
        RecordCase FileNumber, "PROTOTYPE_10", CP, NS, SN, None, None
        SN(1, 7) = "SECTOR"
        RecordCase FileNumber, "PROTOTYPE_11", CP, NS, SN, None, None
        RecordCase FileNumber, "PROTOTYPE_12", CP, NS, None, IX, IC
        SN(1, 7) = "RELATED"
        RecordCase FileNumber, "PROTOTYPE_13", CP, NS, SN, IX, IC
        Bad = Rows(Array("NS1", "BANK", 10000000#, 3#, "N", "Y"), _
            Array("NS2", "TECH", 5000000#, 2#, "Y", "Y"), _
            Array("NS3", "BANK", 10000000#, 3#, "N", "Y"))
        RecordCase FileNumber, "PROTOTYPE_14", CP, Bad, None, None, None
        Bad = OneNS
        Bad(1, 3) = 0#
        RecordCase FileNumber, "PROTOTYPE_15", OneCP, Bad, None, None, None
        SN(1, 7) = "DIRECT"
        SN(1, 6) = 20000000#
        RecordCase FileNumber, "PROTOTYPE_16", CP, NS, SN, None, None
        Bad = NS
        Bad(1, 3) = Empty
        RecordCase FileNumber, "PROTOTYPE_17", CP, Bad, None, None, None
        Bad = NS
        Bad(1, 3) = -1#
        RecordCase FileNumber, "PROTOTYPE_18", CP, Bad, None, None, None
        Bad = NS
        Bad(1, 4) = 0#
        RecordCase FileNumber, "PROTOTYPE_19", CP, Bad, None, None, None
        Bad = NS
        Bad(2, 1) = "NS1"
        RecordCase FileNumber, "PROTOTYPE_20", CP, Bad, None, None, None
        Bad = NS
        Bad(1, 2) = "UNKNOWN"
        RecordCase FileNumber, "PROTOTYPE_21", CP, Bad, None, None, None
        Bad = CP
        Bad(1, 3) = "UNKNOWN"
        RecordCase FileNumber, "PROTOTYPE_22", Bad, NS, None, None, None
        Bad = IC
        Bad(1, 5) = 0.5
        RecordCase FileNumber, "PROTOTYPE_23", CP, NS, None, IX, Bad
        Bad = SN
        Bad(1, 8) = "N"
        RecordCase FileNumber, "PROTOTYPE_24", CP, NS, Bad, None, None
        Bad = NS
        Bad(1, 3) = "10000000"
        RecordCase FileNumber, "PROTOTYPE_25", CP, Bad, None, None, None
        Bad = IC
        Bad(1, 1) = "UNKNOWN"
        RecordCase FileNumber, "PROTOTYPE_26", CP, NS, None, IX, Bad
        Bad = IC
        Bad(2, 2) = "NAME1"
        RecordCase FileNumber, "PROTOTYPE_27", CP, NS, None, IX, Bad
        Bad = NS
        Bad(1, 6) = "N"
        RecordCase FileNumber, "PROTOTYPE_28", CP, Bad, None, None, None

'------------------------------------------------------------------------------
' DUPLICATE IDENTIFIERS
'------------------------------------------------------------------------------
    'Duplicates that differ in case or surrounding spaces, first or last row
        Bad = Rows(Array("BANK", "Bank A", "FIN", "CQS1_3"), Array("bank", "Bank B", "FIN", "CQS1_3"))
        RecordCase FileNumber, "CP_DUPLICATE_CASE", Bad, NS, None, None, None
        Bad = Rows(Array("BANK", "Bank A", "FIN", "CQS1_3"), Array(" BANK ", "Bank B", "FIN", "CQS1_3"))
        RecordCase FileNumber, "CP_DUPLICATE_SPACES", Bad, NS, None, None, None
        Bad = Rows(Array("BANK", "Bank A", "FIN", "CQS1_3"), _
            Array("TECH", "Technology B", "TECH", "CQS1_3"), _
            Array("Bank", "Bank C", "FIN", "CQS1_3"))
        RecordCase FileNumber, "CP_DUPLICATE_LAST_ROW", Bad, NS, None, None, None
    'The first of several errors in one table, in either order
        Bad = Rows(Array("BANK", "Bank A", "FIN", "CQS1_3"), _
            Array(" ", "Blank", "FIN", "CQS1_3"), _
            Array("BANK", "Bank C", "FIN", "CQS1_3"))
        RecordCase FileNumber, "CP_BLANK_BEFORE_DUPLICATE", Bad, NS, None, None, None
        Bad = Rows(Array("BANK", "Bank A", "FIN", "CQS1_3"), _
            Array("BANK", "Bank B", "FIN", "CQS1_3"), _
            Array(" ", "Blank", "FIN", "CQS1_3"))
        RecordCase FileNumber, "CP_DUPLICATE_BEFORE_BLANK", Bad, NS, None, None, None
        Bad = Rows(Array("BANK", "Bank A", "FIN", "CQS1_3"), Array(123#, "Number", "FIN", "CQS1_3"))
        RecordCase FileNumber, "CP_IDENTIFIER_NOT_TEXT", Bad, NS, None, None, None
    'A duplicate in each of the other tables, and in two tables at once
        Bad = Rows(Array("NS1", "BANK", 10000000#, 3#, "N", "Y"), Array("ns1", "TECH", 5000000#, 2#, "Y", "Y"))
        RecordCase FileNumber, "NS_DUPLICATE_CASE", CP, Bad, None, None, None
        Bad = Rows(Array("H1", "BANK", "FIN", "CQS1_3", 3#, 2000000#, "DIRECT", "Y"), _
            Array("h1", "TECH", "TECH", "CQS1_3", 2#, 1000000#, "SECTOR", "Y"))
        RecordCase FileNumber, "SN_DUPLICATE_CASE", CP, NS, Bad, None, None
        Bad = Rows(Array("IDX1", 4#, 1000000#, "Y"), Array("idx1", 2#, 500000#, "Y"))
        RecordCase FileNumber, "IX_DUPLICATE_CASE", CP, NS, None, Bad, IC
        RecordCase FileNumber, "CP_AND_NS_DUPLICATES", Rows(Array("BANK", "Bank A", "FIN", "CQS1_3"), _
            Array("BANK", "Bank B", "FIN", "CQS1_3")), _
            Rows(Array("NS1", "BANK", 10000000#, 3#, "N", "Y"), _
                Array("NS1", "BANK", 5000000#, 2#, "Y", "Y")), None, None, None

'------------------------------------------------------------------------------
' REFERENCES
'------------------------------------------------------------------------------
    'A reference found despite case or spaces, and one not found
        Bad = NS
        Bad(1, 2) = "bank"
        Bad(2, 2) = " TECH "
        RecordCase FileNumber, "NS_REFERENCE_CASE_AND_SPACES", CP, Bad, None, None, None
        Bad = SN
        Bad(1, 2) = "NOBANK"
        RecordCase FileNumber, "SN_REFERENCE_UNKNOWN", CP, NS, Bad, None, None
        Bad = IC
        Bad(2, 1) = "idx1"
        RecordCase FileNumber, "IC_REFERENCE_CASE", CP, NS, None, IX, Bad
        RecordCase FileNumber, "IC_WITHOUT_INDEX_TABLE", CP, NS, None, None, IC
    'An unknown index before a repeated constituent: the first error wins
        Bad = Rows(Array("IDX1", "NAME1", "FIN", "CQS1_3", 0.6), _
            Array("IDX9", "NAME2", "TECH", "CQS1_3", 0.4), _
            Array("IDX1", "NAME1", "TECH", "CQS1_3", 0.4))
        RecordCase FileNumber, "IC_UNKNOWN_BEFORE_DUPLICATE", CP, NS, None, IX, Bad

'------------------------------------------------------------------------------
' INDEX CONSTITUENTS
'------------------------------------------------------------------------------
    'A repeated pair in another case, the same name in two indices, a blank name
        Bad = Rows(Array("IDX1", "NAME1", "FIN", "CQS1_3", 0.6), Array("idx1", " name1 ", "TECH", "CQS1_3", 0.4))
        RecordCase FileNumber, "IC_DUPLICATE_PAIR_CASE", CP, NS, None, IX, Bad
        RecordCase FileNumber, "IC_SAME_NAME_TWO_INDICES", CP, NS, None, _
            Rows(Array("IDX1", 4#, 1000000#, "Y"), Array("IDX2", 2#, 500000#, "Y")), _
            Rows(Array("IDX1", "NAME1", "FIN", "CQS1_3", 0.6), _
                Array("IDX2", "NAME1", "FIN", "CQS1_3", 1#), _
                Array("IDX1", "NAME2", "TECH", "CQS1_3", 0.4))
        Bad = IC
        Bad(2, 2) = vbNullString
        RecordCase FileNumber, "IC_BLANK_NAME", CP, NS, None, IX, Bad

'------------------------------------------------------------------------------
' IDENTIFIERS OUTSIDE ASCII AND PUNCTUATION
'------------------------------------------------------------------------------
    'Counterparty pairs that a text comparison may or may not take as equal
        RecordCase FileNumber, "CP_ACCENT_CASE", Rows(Array("CAF" & ChrW$(201), "Cafe A", "FIN", "CQS1_3"), _
            Array("caf" & ChrW$(233), "Cafe B", "FIN", "CQS1_3")), _
            Rows(Array("NS1", "CAF" & ChrW$(201), 10000000#, 3#, "N", "Y")), None, None, None
        RecordCase FileNumber, "CP_HYPHEN", Rows(Array("CO-OP", "Coop A", "FIN", "CQS1_3"), _
            Array("COOP", "Coop B", "FIN", "CQS1_3")), _
            Rows(Array("NS1", "CO-OP", 10000000#, 3#, "N", "Y"), _
                Array("NS2", "COOP", 5000000#, 2#, "Y", "Y")), None, None, None
        RecordCase FileNumber, "CP_APOSTROPHE", Rows(Array("O'BRIEN", "Obrien A", "FIN", "CQS1_3"), _
            Array("OBRIEN", "Obrien B", "FIN", "CQS1_3")), _
            Rows(Array("NS1", "O'BRIEN", 10000000#, 3#, "N", "Y"), _
                Array("NS2", "OBRIEN", 5000000#, 2#, "Y", "Y")), None, None, None
        RecordCase FileNumber, "CP_SHARP_S", Rows(Array("STRASSE", "Strasse A", "FIN", "CQS1_3"), _
            Array("STRA" & ChrW$(223) & "E", "Strasse B", "FIN", "CQS1_3")), _
            Rows(Array("NS1", "STRASSE", 10000000#, 3#, "N", "Y"), _
                Array("NS2", "STRA" & ChrW$(223) & "E", 5000000#, 2#, "Y", "Y")), None, None, None
    'A reference in full-width letters to an ASCII identifier
        Bad = NS
        Bad(1, 2) = ChrW$(&HFF22) & ChrW$(&HFF21) & ChrW$(&HFF2E) & ChrW$(&HFF2B)
        RecordCase FileNumber, "NS_REFERENCE_FULL_WIDTH", CP, Bad, None, None, None

End Sub


Private Sub BuildLargeCase( _
    ByRef CP As Variant, _
    ByRef NS As Variant, _
    ByRef SN As Variant, _
    ByRef IX As Variant, _
    ByRef IC As Variant)
'
'==============================================================================
'                                BuildLargeCase
'------------------------------------------------------------------------------
' PURPOSE
'   Fill the five tables of a valid large case, the same on every run: no
'   random numbers, every counterparty with at least one netting set, and
'   references that differ from the identifiers in case or spaces.
'
' INPUTS
'   CP, NS, SN, IX, IC: replaced by the generated tables (ByRef outputs).
'
' UPDATED
'   2026-11-29
'==============================================================================
'

'------------------------------------------------------------------------------
' DECLARE
'------------------------------------------------------------------------------
    Dim Sectors        As Variant    'Valid sector codes, cycled
    Dim Qualities      As Variant    'Valid credit quality codes, cycled
    Dim Relations      As Variant    'Valid hedge relationships, cycled
    Dim Row            As Long       'Row being filled
    Dim Owner          As Long       'Row of the table a reference points to
    Dim Reference      As String     'Identifier as the referring table spells it

'------------------------------------------------------------------------------
' COUNTERPARTIES
'------------------------------------------------------------------------------
    'One row per counterparty, sectors and qualities cycled
        Sectors = Array("SOV", "PSE", "FIN", "OTHER", "IND", "CONS", "TECH", "HEALTH")
        Qualities = Array("CQS1_3", "CQS4_6", "UNRATED")
        Relations = Array("DIRECT", "RELATED", "SECTOR")
        ReDim CP(1 To LARGE_COUNTERPARTIES, 1 To 4)
        For Row = 1 To LARGE_COUNTERPARTIES
            CP(Row, 1) = "CP" & Format$(Row, "0000")
            CP(Row, 2) = "Counterparty " & CStr(Row)
            CP(Row, 3) = Sectors(Row Mod 8)
            CP(Row, 4) = Qualities(Row Mod 3)
        Next Row

'------------------------------------------------------------------------------
' NETTING SETS
'------------------------------------------------------------------------------
    'Counterparties in turn, so that each one has a netting set
        ReDim NS(1 To LARGE_NETTING_SETS, 1 To 6)
        For Row = 1 To LARGE_NETTING_SETS
            Owner = ((Row - 1) Mod LARGE_COUNTERPARTIES) + 1
            Reference = "CP" & Format$(Owner, "0000")
            Select Case Row Mod 3
                Case 1
                    Reference = LCase$(Reference)
                Case 2
                    Reference = " " & Reference & " "
                Case Else
            End Select
            NS(Row, 1) = "NS" & Format$(Row, "00000")
            NS(Row, 2) = Reference
            NS(Row, 3) = 1000000# + CDbl(Row Mod 97) * 12345.5
            NS(Row, 4) = 0.5 + CDbl(Row Mod 20) * 0.25
            NS(Row, 5) = IIf(Row Mod 5 = 0, "Y", "N")
            NS(Row, 6) = "Y"
        Next Row

'------------------------------------------------------------------------------
' SINGLE-NAME HEDGES
'------------------------------------------------------------------------------
    'Counterparties in a stride of 7, relationships cycled
        ReDim SN(1 To LARGE_HEDGES, 1 To 8)
        For Row = 1 To LARGE_HEDGES
            Owner = ((Row * 7 - 1) Mod LARGE_COUNTERPARTIES) + 1
            SN(Row, 1) = "SN" & Format$(Row, "0000")
            SN(Row, 2) = IIf(Row Mod 2 = 0, LCase$("CP" & Format$(Owner, "0000")), "CP" & Format$(Owner, "0000"))
            SN(Row, 3) = Sectors(Row Mod 8)
            SN(Row, 4) = Qualities(Row Mod 3)
            SN(Row, 5) = 1# + CDbl(Row Mod 9) * 0.5
            SN(Row, 6) = 100000# + CDbl(Row Mod 13) * 5000#
            SN(Row, 7) = Relations(Row Mod 3)
            SN(Row, 8) = "Y"
        Next Row

'------------------------------------------------------------------------------
' INDICES AND CONSTITUENTS
'------------------------------------------------------------------------------
    'Each index has LARGE_PER_INDEX constituents of weight 0.1, rows interleaved
        ReDim IX(1 To LARGE_INDICES, 1 To 4)
        For Row = 1 To LARGE_INDICES
            IX(Row, 1) = "IX" & Format$(Row, "000")
            IX(Row, 2) = 1# + CDbl(Row Mod 6)
            IX(Row, 3) = 2000000# + CDbl(Row) * 1000#
            IX(Row, 4) = "Y"
        Next Row
        ReDim IC(1 To LARGE_INDICES * LARGE_PER_INDEX, 1 To 5)
        For Row = 1 To LARGE_INDICES * LARGE_PER_INDEX
            Owner = ((Row - 1) Mod LARGE_INDICES) + 1
            Reference = "IX" & Format$(Owner, "000")
            IC(Row, 1) = IIf(Row Mod 4 = 0, LCase$(Reference), Reference)
            IC(Row, 2) = "NAME" & Format$(((Row - 1) \ LARGE_INDICES) + 1, "00")
            IC(Row, 3) = Sectors(Row Mod 8)
            IC(Row, 4) = Qualities(Row Mod 3)
            IC(Row, 5) = 1# / CDbl(LARGE_PER_INDEX)
        Next Row

End Sub


Private Function TextComparePairs() As Variant
'
'==============================================================================
'                               TextComparePairs
'------------------------------------------------------------------------------
' PURPOSE
'   Return the identifier pairs of SaveTextCompareEvidence: case, accents,
'   full-width letters, punctuation, ligatures, kana and dotted letters.
'   Characters outside ASCII are built with ChrW$, so the source stays ASCII.
'
' UPDATED
'   2026-11-29
'==============================================================================
'

'------------------------------------------------------------------------------
' RETURN VALUE
'------------------------------------------------------------------------------
    'One two-element array per pair
        TextComparePairs = Array( _
            Array("BANK", "bank"), _
            Array("CAF" & ChrW$(201), "caf" & ChrW$(233)), _
            Array("CAFE", "CAF" & ChrW$(201)), _
            Array("BANK", ChrW$(&HFF22) & ChrW$(&HFF21) & ChrW$(&HFF2E) & ChrW$(&HFF2B)), _
            Array("CO-OP", "COOP"), _
            Array("O'BRIEN", "OBRIEN"), _
            Array("A" & ChrW$(&HAD) & "B", "AB"), _
            Array("A B", "AB"), _
            Array("STRASSE", "STRA" & ChrW$(223) & "E"), _
            Array(ChrW$(198), "AE"), _
            Array(ChrW$(&HFB01), "fi"), _
            Array("I", ChrW$(&H131)), _
            Array(ChrW$(&H130), "i"), _
            Array(ChrW$(&H3042), ChrW$(&H30A2)), _
            Array("NS1", "NS01"))

End Function


'
'------------------------------------------------------------------------------
'
'                                   RECORDING
'
'------------------------------------------------------------------------------
'

Private Sub RecordCase( _
    ByVal FileNumber As Integer, _
    ByVal CaseName As String, _
    ByVal CP As Variant, _
    ByVal NS As Variant, _
    ByVal SN As Variant, _
    ByVal IX As Variant, _
    ByVal IC As Variant)
'
'==============================================================================
'                                  RecordCase
'------------------------------------------------------------------------------
' PURPOSE
'   Run CORE_BACVA.Calculate on one case and write its outcome: the error
'   it raised, or every element of the array it returned.
'
' ERROR POLICY
'   An error of Calculate is the recorded outcome. A file error propagates.
'
' UPDATED
'   2026-11-29
'==============================================================================
'

'------------------------------------------------------------------------------
' DECLARE
'------------------------------------------------------------------------------
    Dim Result        As Variant    'Array returned by Calculate
    Dim Position      As Long       'Element of that array
    Dim ErrNumber     As Long       'Error raised by Calculate; 0 for none
    Dim ErrSource     As String     'Its source
    Dim ErrText       As String     'Its description

'------------------------------------------------------------------------------
' RUN
'------------------------------------------------------------------------------
    'Capture the error of this one call and restore normal handling at once
        On Error Resume Next
        Result = CORE_BACVA.Calculate(CP, NS, SN, IX, IC)
        ErrNumber = Err.Number
        ErrSource = Err.Source
        ErrText = Err.Description
        On Error GoTo 0

'------------------------------------------------------------------------------
' WRITE
'------------------------------------------------------------------------------
    'The case name, then its error or its values
        Print #FileNumber, "CASE " & CaseName
        If ErrNumber <> 0 Then
            Print #FileNumber, "ERROR " & CStr(ErrNumber) & " " & Escaped(ErrSource) & " " & Escaped(ErrText)
        Else
            For Position = LBound(Result) To UBound(Result)
                WriteValue FileNumber, CStr(Position), Result(Position)
            Next Position
        End If

End Sub


Private Sub WriteValue( _
    ByVal FileNumber As Integer, _
    ByVal Position As String, _
    ByRef Value As Variant)
'
'==============================================================================
'                                  WriteValue
'------------------------------------------------------------------------------
' PURPOSE
'   Write one element of a result: a scalar on one line, or a two-dimensional
'   table cell by cell, each line prefixed by its position.
'
' INPUTS
'   Value: ByRef so that a large table is not copied; it is only read.
'
' UPDATED
'   2026-11-29
'==============================================================================
'

'------------------------------------------------------------------------------
' DECLARE
'------------------------------------------------------------------------------
    Dim RowIndex      As Long    'Row of a table
    Dim ColumnIndex   As Long    'Column of a table

'------------------------------------------------------------------------------
' WRITE
'------------------------------------------------------------------------------
    'A table cell by cell, row-major
        If IsArray(Value) Then
            For RowIndex = LBound(Value, 1) To UBound(Value, 1)
                For ColumnIndex = LBound(Value, 2) To UBound(Value, 2)
                    Print #FileNumber, Position & "(" & CStr(RowIndex) & "," & CStr(ColumnIndex) & ")=" & _
                        Scalar(Value(RowIndex, ColumnIndex))
                Next ColumnIndex
            Next RowIndex
        Else
            Print #FileNumber, Position & "=" & Scalar(Value)
        End If

End Sub


Private Function Scalar( _
    ByVal Value As Variant) As String
'
'==============================================================================
'                                    Scalar
'------------------------------------------------------------------------------
' PURPOSE
'   Return a scalar as "<type>:<value>": D and the 16 hexadecimal digits of a
'   Double, S and an escaped String, E for Empty, or the type name and CStr.
'
' UPDATED
'   2026-11-29
'==============================================================================
'

'------------------------------------------------------------------------------
' DECLARE
'------------------------------------------------------------------------------
    Dim Box        As DoubleValue    'The Double to write
    Dim Bytes      As DoubleBytes    'Its bytes
    Dim Index      As Long           'Byte position, high byte first
    Dim Hex16      As String         'The hexadecimal digits

'------------------------------------------------------------------------------
' RETURN VALUE
'------------------------------------------------------------------------------
    'Pick the representation for the value's type
        Select Case VarType(Value)
            Case vbDouble
                Box.Value = Value
                LSet Bytes = Box
                For Index = 7 To 0 Step -1
                    Hex16 = Hex16 & Right$("0" & Hex$(Bytes.Bytes(Index)), 2)
                Next Index
                Scalar = "D:" & Hex16
            Case vbString
                Scalar = "S:" & Escaped(CStr(Value))
            Case vbEmpty
                Scalar = "E"
            Case Else
                Scalar = TypeName(Value) & ":" & Escaped(CStr(Value))
        End Select

End Function


Private Function Escaped( _
    ByVal Source As String) As String
'
'==============================================================================
'                                   Escaped
'------------------------------------------------------------------------------
' PURPOSE
'   Return Source with every character outside printable ASCII, and the
'   backslash, written as \u followed by four hexadecimal digits, so that the
'   files hold ASCII only and keep every character exactly.
'
' UPDATED
'   2026-11-29
'==============================================================================
'

'------------------------------------------------------------------------------
' DECLARE
'------------------------------------------------------------------------------
    Dim Index         As Long      'Character position
    Dim Code          As Long      'Its UTF-16 code unit
    Dim EscapedText   As String    'The escaped text

'------------------------------------------------------------------------------
' RETURN VALUE
'------------------------------------------------------------------------------
    'Keep printable ASCII other than the backslash; escape everything else
        For Index = 1 To Len(Source)
            Code = AscW(Mid$(Source, Index, 1)) And &HFFFF&
            If Code >= 32 And Code <= 126 And Code <> 92 Then
                EscapedText = EscapedText & ChrW$(Code)
            Else
                EscapedText = EscapedText & "\u" & Right$("000" & Hex$(Code), 4)
            End If
        Next Index
        Escaped = EscapedText

End Function


Private Function Rows( _
    ParamArray Items() As Variant) As Variant
'
'==============================================================================
'                                     Rows
'------------------------------------------------------------------------------
' PURPOSE
'   Return a one-based table built from one Array per row, as in
'   TEST_Prototype.
'
' UPDATED
'   2026-11-29
'==============================================================================
'

'------------------------------------------------------------------------------
' DECLARE
'------------------------------------------------------------------------------
    Dim Table         As Variant    'The table being built
    Dim Item          As Variant    'One row's Array
    Dim RowIndex      As Long       'Row of Items
    Dim ColumnIndex   As Long       'Column of a row

'------------------------------------------------------------------------------
' RETURN VALUE
'------------------------------------------------------------------------------
    'Size the table on the first row, then copy each row
        Item = Items(0)
        ReDim Table(1 To UBound(Items) + 1, 1 To UBound(Item) + 1)
        For RowIndex = 0 To UBound(Items)
            Item = Items(RowIndex)
            For ColumnIndex = 0 To UBound(Item)
                Table(RowIndex + 1, ColumnIndex + 1) = Item(ColumnIndex)
            Next ColumnIndex
        Next RowIndex
        Rows = Table

End Function


Private Sub CloseAndRaise( _
    ByVal FileNumber As Integer)
'
'==============================================================================
'                                CloseAndRaise
'------------------------------------------------------------------------------
' PURPOSE
'   Close FileNumber after a file error and raise that error unchanged.
'
' ERROR POLICY
'   The saved error is raised; an error of Close is not allowed to replace it.
'
' UPDATED
'   2026-11-29
'==============================================================================
'

'------------------------------------------------------------------------------
' DECLARE
'------------------------------------------------------------------------------
    Dim ErrNumber        As Long      'File error number
    Dim ErrSource        As String    'File error source
    Dim ErrDescription   As String    'File error description

'------------------------------------------------------------------------------
' CLOSE AND RAISE
'------------------------------------------------------------------------------
    'Save the error, close the file, then raise the saved error
        ErrNumber = Err.Number
        ErrSource = Err.Source
        ErrDescription = Err.Description
        On Error Resume Next
        Close #FileNumber
        On Error GoTo 0
        Err.Raise ErrNumber, ErrSource, ErrDescription

End Sub
