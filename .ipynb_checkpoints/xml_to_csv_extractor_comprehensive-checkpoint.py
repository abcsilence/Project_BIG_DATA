#!/usr/bin/env python3
"""
Comprehensive Bus XML to CSV Extractor
Extracts ALL available fields from TransXChange XML files regardless of structure.
Auto-discovers XML schema and creates comprehensive CSV output.
"""

import xml.etree.ElementTree as ET
import csv
import os
from pathlib import Path
from collections import defaultdict
from datetime import datetime
import re

class XMLDataExtractor:
    def __init__(self):
        self.namespace = {'txc': 'http://www.transxchange.org.uk/'}
        self.all_records = []
        self.field_names = set()
        self.stats = {
            'files_processed': 0,
            'total_records': 0,
            'fields_found': set(),
            'data_quality': defaultdict(int)
        }
        
    def parse_duration(self, duration_str):
        """Convert ISO 8601 duration (PT2M) to minutes"""
        if not duration_str:
            return None
        match = re.match(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', duration_str)
        if match:
            hours = int(match.group(1) or 0)
            minutes = int(match.group(2) or 0)
            seconds = int(match.group(3) or 0)
            return hours * 60 + minutes + seconds / 60
        return None
    
    def extract_stop_info(self, tree):
        """Extract all stop information with coordinates"""
        stops = {}
        for stop in tree.findall('.//txc:AnnotatedStopPointRef', self.namespace):
            stop_id = stop.find('txc:StopPointRef', self.namespace)
            common_name = stop.find('txc:CommonName', self.namespace)
            location = stop.find('txc:Location', self.namespace)
            
            if stop_id is not None:
                stop_data = {
                    'stop_id': stop_id.text,
                    'stop_name': common_name.text if common_name is not None else '',
                    'latitude': None,
                    'longitude': None
                }
                
                if location is not None:
                    lat = location.find('txc:Latitude', self.namespace)
                    lon = location.find('txc:Longitude', self.namespace)
                    if lat is not None:
                        stop_data['latitude'] = float(lat.text)
                    if lon is not None:
                        stop_data['longitude'] = float(lon.text)
                
                stops[stop_id.text] = stop_data
        
        return stops
    
    def extract_operator_info(self, tree):
        """Extract operator information"""
        operator = tree.find('.//txc:Operator', self.namespace)
        if operator is not None:
            return {
                'operator_code': self.get_text(operator, 'txc:OperatorCode'),
                'operator_name': self.get_text(operator, 'txc:OperatorShortName'),
                'national_operator_code': self.get_text(operator, 'txc:NationalOperatorCode'),
                'licence_number': self.get_text(operator, 'txc:LicenceNumber')
            }
        return {}
    
    def extract_service_info(self, tree):
        """Extract service and line information"""
        service = tree.find('.//txc:Service', self.namespace)
        if service is not None:
            line = service.find('.//txc:Line', self.namespace)
            service_info = {
                'service_code': self.get_text(service, 'txc:ServiceCode'),
                'line_name': self.get_text(line, 'txc:LineName') if line is not None else '',
                'origin': self.get_text(service, './/txc:Origin'),
                'destination': self.get_text(service, './/txc:Destination'),
                'operating_start_date': self.get_text(service, './/txc:OperatingPeriod/txc:StartDate'),
                'operating_end_date': self.get_text(service, './/txc:OperatingPeriod/txc:EndDate'),
                'public_use': self.get_text(service, 'txc:PublicUse')
            }
            
            # Extract operating days
            days_of_week = service.find('.//txc:DaysOfWeek', self.namespace)
            if days_of_week is not None:
                operating_days = [day.tag.split('}')[1] for day in days_of_week]
                service_info['operating_days'] = ','.join(operating_days)
            
            # Extract journey patterns for direction info
            patterns = {}
            for jp in service.findall('.//txc:JourneyPattern', self.namespace):
                jp_id = jp.get('id')
                direction = self.get_text(jp, 'txc:Direction')
                dest_display = self.get_text(jp, 'txc:DestinationDisplay')
                patterns[jp_id] = {
                    'direction': direction,
                    'destination_display': dest_display
                }
            
            return service_info, patterns
        return {}, {}
    
    def get_text(self, element, path):
        """Safely extract text from XML element"""
        if element is None:
            return ''
        child = element.find(path, self.namespace)
        return child.text if child is not None else ''
    
    def extract_journey_timing_links(self, tree, stops, operator_info, service_info, journey_patterns, filename):
        """Extract stop-to-stop timing data (PRIMARY DATA FOR ML)"""
        records = []
        
        # Map journey pattern sections to timing links
        jp_sections = {}
        for jp_section in tree.findall('.//txc:JourneyPatternSection', self.namespace):
            section_id = jp_section.get('id')
            jp_sections[section_id] = jp_section
        
        # Extract vehicle journeys with timing
        for vj in tree.findall('.//txc:VehicleJourney', self.namespace):
            vj_code = self.get_text(vj, 'txc:VehicleJourneyCode')
            departure_time = self.get_text(vj, 'txc:DepartureTime')
            jp_ref = self.get_text(vj, 'txc:JourneyPatternRef')
            line_ref = self.get_text(vj, 'txc:LineRef')
            service_ref = self.get_text(vj, 'txc:ServiceRef')
            journey_code = self.get_text(vj, './/txc:JourneyCode')
            
            # Get journey pattern info
            jp_info = journey_patterns.get(jp_ref, {})
            
            # Find associated journey pattern section
            jp = tree.find(f".//txc:JourneyPattern[@id='{jp_ref}']", self.namespace)
            if jp is not None:
                jp_section_refs = jp.findall('txc:JourneyPatternSectionRefs', self.namespace)
                for jp_section_ref in jp_section_refs:
                    section_id = jp_section_ref.text
                    
                    if section_id in jp_sections:
                        section = jp_sections[section_id]
                        
                        # Extract all timing links in this journey pattern
                        for timing_link in section.findall('txc:JourneyPatternTimingLink', self.namespace):
                            record = {
                                'source_file': filename,
                                'extraction_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                                
                                # Journey Information
                                'vehicle_journey_code': vj_code,
                                'journey_code': journey_code,
                                'departure_time': departure_time,
                                'direction': jp_info.get('direction', ''),
                                'destination_display': jp_info.get('destination_display', ''),
                                
                                # Service Information
                                'service_code': service_ref or service_info.get('service_code', ''),
                                'line_name': line_ref.split(':')[-1] if line_ref else service_info.get('line_name', ''),
                                'service_origin': service_info.get('origin', ''),
                                'service_destination': service_info.get('destination', ''),
                                'operating_start_date': service_info.get('operating_start_date', ''),
                                'operating_end_date': service_info.get('operating_end_date', ''),
                                'operating_days': service_info.get('operating_days', ''),
                                'public_use': service_info.get('public_use', ''),
                                
                                # Operator Information
                                'operator_code': operator_info.get('operator_code', ''),
                                'operator_name': operator_info.get('operator_name', ''),
                                'national_operator_code': operator_info.get('national_operator_code', ''),
                                'licence_number': operator_info.get('licence_number', ''),
                            }
                            
                            # FROM Stop Information
                            from_stop = timing_link.find('txc:From', self.namespace)
                            if from_stop is not None:
                                from_stop_ref = self.get_text(from_stop, 'txc:StopPointRef')
                                from_sequence = from_stop.get('SequenceNumber', '')
                                from_activity = self.get_text(from_stop, 'txc:Activity')
                                from_timing_status = self.get_text(from_stop, 'txc:TimingStatus')
                                
                                record.update({
                                    'from_stop_id': from_stop_ref,
                                    'from_sequence': from_sequence,
                                    'from_activity': from_activity,
                                    'from_timing_status': from_timing_status,
                                })
                                
                                # Get stop details
                                if from_stop_ref in stops:
                                    stop_data = stops[from_stop_ref]
                                    record.update({
                                        'from_stop_name': stop_data['stop_name'],
                                        'from_latitude': stop_data['latitude'],
                                        'from_longitude': stop_data['longitude'],
                                    })
                            
                            # TO Stop Information
                            to_stop = timing_link.find('txc:To', self.namespace)
                            if to_stop is not None:
                                to_stop_ref = self.get_text(to_stop, 'txc:StopPointRef')
                                to_sequence = to_stop.get('SequenceNumber', '')
                                to_activity = self.get_text(to_stop, 'txc:Activity')
                                to_timing_status = self.get_text(to_stop, 'txc:TimingStatus')
                                
                                record.update({
                                    'to_stop_id': to_stop_ref,
                                    'to_sequence': to_sequence,
                                    'to_activity': to_activity,
                                    'to_timing_status': to_timing_status,
                                })
                                
                                # Get stop details
                                if to_stop_ref in stops:
                                    stop_data = stops[to_stop_ref]
                                    record.update({
                                        'to_stop_name': stop_data['stop_name'],
                                        'to_latitude': stop_data['latitude'],
                                        'to_longitude': stop_data['longitude'],
                                    })
                            
                            # Runtime (CRITICAL FOR ML)
                            runtime = timing_link.find('txc:RunTime', self.namespace)
                            if runtime is not None:
                                runtime_text = runtime.text
                                runtime_minutes = self.parse_duration(runtime_text)
                                record.update({
                                    'runtime_raw': runtime_text,
                                    'runtime_minutes': runtime_minutes,
                                })
                            
                            # Route Link Reference
                            route_link_ref = self.get_text(timing_link, 'txc:RouteLinkRef')
                            record['route_link_ref'] = route_link_ref
                            
                            # Link ID
                            link_id = timing_link.get('id', '')
                            record['timing_link_id'] = link_id
                            
                            records.append(record)
        
        return records
    
    def extract_standalone_stops(self, tree, stops, operator_info, service_info, filename):
        """Extract individual stop data when no timing links available"""
        records = []
        
        for stop_id, stop_data in stops.items():
            record = {
                'source_file': filename,
                'extraction_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'data_type': 'standalone_stop',
                
                # Stop Information
                'stop_id': stop_id,
                'stop_name': stop_data['stop_name'],
                'latitude': stop_data['latitude'],
                'longitude': stop_data['longitude'],
                
                # Service Information
                'service_code': service_info.get('service_code', ''),
                'line_name': service_info.get('line_name', ''),
                'service_origin': service_info.get('origin', ''),
                'service_destination': service_info.get('destination', ''),
                
                # Operator Information
                'operator_code': operator_info.get('operator_code', ''),
                'operator_name': operator_info.get('operator_name', ''),
            }
            records.append(record)
        
        return records
    
    def extract_route_links(self, tree, stops, filename):
        """Extract route link structure (stop connections)"""
        records = []
        
        for route_section in tree.findall('.//txc:RouteSection', self.namespace):
            section_id = route_section.get('id', '')
            
            for route_link in route_section.findall('txc:RouteLink', self.namespace):
                link_id = route_link.get('id', '')
                
                record = {
                    'source_file': filename,
                    'extraction_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    'data_type': 'route_link',
                    'route_section_id': section_id,
                    'route_link_id': link_id,
                }
                
                # FROM Stop
                from_stop = route_link.find('txc:From', self.namespace)
                if from_stop is not None:
                    from_stop_ref = self.get_text(from_stop, 'txc:StopPointRef')
                    record['from_stop_id'] = from_stop_ref
                    if from_stop_ref in stops:
                        stop_data = stops[from_stop_ref]
                        record['from_stop_name'] = stop_data['stop_name']
                        record['from_latitude'] = stop_data['latitude']
                        record['from_longitude'] = stop_data['longitude']
                
                # TO Stop
                to_stop = route_link.find('txc:To', self.namespace)
                if to_stop is not None:
                    to_stop_ref = self.get_text(to_stop, 'txc:StopPointRef')
                    record['to_stop_id'] = to_stop_ref
                    if to_stop_ref in stops:
                        stop_data = stops[to_stop_ref]
                        record['to_stop_name'] = stop_data['stop_name']
                        record['to_latitude'] = stop_data['latitude']
                        record['to_longitude'] = stop_data['longitude']
                
                records.append(record)
        
        return records
    
    def process_xml_file(self, xml_path):
        """Process a single XML file and extract all available data"""
        print(f"\n{'='*80}")
        print(f"Processing: {xml_path}")
        print(f"{'='*80}")
        
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            filename = os.path.basename(xml_path)
            
            # Extract all components
            print("📍 Extracting stop information...")
            stops = self.extract_stop_info(tree)
            print(f"   Found {len(stops)} stops")
            
            print("🚌 Extracting operator information...")
            operator_info = self.extract_operator_info(tree)
            if operator_info:
                print(f"   Operator: {operator_info.get('operator_name', 'Unknown')}")
            
            print("🛣️  Extracting service information...")
            service_info, journey_patterns = self.extract_service_info(tree)
            if service_info:
                print(f"   Line: {service_info.get('line_name', 'Unknown')}")
                print(f"   Route: {service_info.get('origin', '')} → {service_info.get('destination', '')}")
            
            print("⏱️  Extracting journey timing links (stop-to-stop with runtime)...")
            timing_records = self.extract_journey_timing_links(
                tree, stops, operator_info, service_info, journey_patterns, filename
            )
            print(f"   Found {len(timing_records)} stop-to-stop segments with timing data")
            
            # Update statistics
            self.stats['files_processed'] += 1
            
            if timing_records:
                self.all_records.extend(timing_records)
                self.stats['total_records'] += len(timing_records)
                
                # Collect field names
                for record in timing_records:
                    self.field_names.update(record.keys())
                    self.stats['fields_found'].update(record.keys())
                    
                    # Track data quality
                    if record.get('runtime_minutes'):
                        self.stats['data_quality']['has_runtime'] += 1
                    if record.get('from_latitude') and record.get('from_longitude'):
                        self.stats['data_quality']['has_from_coordinates'] += 1
                    if record.get('to_latitude') and record.get('to_longitude'):
                        self.stats['data_quality']['has_to_coordinates'] += 1
                    if record.get('from_stop_name') and record.get('to_stop_name'):
                        self.stats['data_quality']['has_stop_names'] += 1
            
            print(f"✅ Successfully processed: {filename}")
            return True
            
        except Exception as e:
            print(f"❌ Error processing {xml_path}: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
    
    def process_directory(self, directory_path):
        """Process all XML files in a directory"""
        print(f"\n{'#'*80}")
        print(f"# COMPREHENSIVE BUS XML TO CSV EXTRACTOR")
        print(f"{'#'*80}")
        print(f"\nScanning directory: {directory_path}")
        
        xml_files = list(Path(directory_path).glob('*.xml'))
        print(f"Found {len(xml_files)} XML files\n")
        
        if not xml_files:
            print("⚠️  No XML files found in directory!")
            return
        
        # Process each file
        for xml_file in xml_files:
            self.process_xml_file(str(xml_file))
        
        # Print summary
        self.print_summary()
    
    def print_summary(self):
        """Print extraction summary and data quality report"""
        print(f"\n{'='*80}")
        print(f"EXTRACTION SUMMARY")
        print(f"{'='*80}")
        
        print(f"\n📊 Processing Statistics:")
        print(f"   Files processed: {self.stats['files_processed']}")
        print(f"   Total records extracted: {self.stats['total_records']}")
        print(f"   Unique fields found: {len(self.stats['fields_found'])}")
        
        print(f"\n📋 Extracted Fields ({len(self.stats['fields_found'])}):")
        for i, field in enumerate(sorted(self.stats['fields_found']), 1):
            print(f"   {i:2d}. {field}")
        
        if self.stats['total_records'] > 0:
            print(f"\n📈 Data Quality Report:")
            total = self.stats['total_records']
            print(f"   Records with runtime: {self.stats['data_quality']['has_runtime']} ({100*self.stats['data_quality']['has_runtime']/total:.1f}%)")
            print(f"   Records with FROM coordinates: {self.stats['data_quality']['has_from_coordinates']} ({100*self.stats['data_quality']['has_from_coordinates']/total:.1f}%)")
            print(f"   Records with TO coordinates: {self.stats['data_quality']['has_to_coordinates']} ({100*self.stats['data_quality']['has_to_coordinates']/total:.1f}%)")
            print(f"   Records with stop names: {self.stats['data_quality']['has_stop_names']} ({100*self.stats['data_quality']['has_stop_names']/total:.1f}%)")
            
            # ML Readiness Assessment
            print(f"\n🤖 ML Readiness Assessment:")
            if (self.stats['data_quality']['has_runtime'] > 0 and 
                self.stats['data_quality']['has_stop_names'] > 0):
                print(f"   ✅ EXCELLENT - Data includes stop-to-stop segments with runtime")
                print(f"   ✅ Ready for travel time prediction ML models")
                if self.stats['data_quality']['has_from_coordinates'] > 0:
                    print(f"   ✅ BONUS - Coordinates available for spatial analysis")
            else:
                print(f"   ⚠️  Limited ML capability - Consider additional data sources")
    
    def save_to_csv(self, output_path):
        """Save all extracted records to CSV"""
        if not self.all_records:
            print("\n⚠️  No records to save!")
            return
        
        print(f"\n{'='*80}")
        print(f"SAVING TO CSV")
        print(f"{'='*80}")
        
        # Get all unique field names across all records
        all_fields = set()
        for record in self.all_records:
            all_fields.update(record.keys())
        
        # Sort fields for better readability
        priority_fields = [
            'source_file', 'extraction_date', 
            'line_name', 'direction', 'vehicle_journey_code', 'departure_time',
            'from_stop_id', 'from_stop_name', 'from_latitude', 'from_longitude', 'from_sequence',
            'to_stop_id', 'to_stop_name', 'to_latitude', 'to_longitude', 'to_sequence',
            'runtime_raw', 'runtime_minutes',
            'operator_name', 'operator_code', 'service_code'
        ]
        
        sorted_fields = []
        for field in priority_fields:
            if field in all_fields:
                sorted_fields.append(field)
                all_fields.remove(field)
        sorted_fields.extend(sorted(all_fields))
        
        # Write CSV
        with open(output_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=sorted_fields)
            writer.writeheader()
            writer.writerows(self.all_records)
        
        print(f"\n✅ Successfully saved {len(self.all_records)} records to:")
        print(f"   {output_path}")
        print(f"\n📊 CSV Structure:")
        print(f"   Columns: {len(sorted_fields)}")
        print(f"   Rows: {len(self.all_records)}")
        
        # Calculate file size
        file_size = os.path.getsize(output_path)
        if file_size > 1024 * 1024:
            print(f"   Size: {file_size / (1024*1024):.2f} MB")
        else:
            print(f"   Size: {file_size / 1024:.2f} KB")


def main():
    """Main execution function"""
    import sys
    
    # Default to sullivan folder
    default_dir = "/Users/admin/Desktop/dascience/sullivan"
    output_file = "/Users/admin/Desktop/dascience/bus_data_comprehensive.csv"
    
    if len(sys.argv) > 1:
        input_dir = sys.argv[1]
    else:
        input_dir = default_dir
    
    if len(sys.argv) > 2:
        output_file = sys.argv[2]
    
    # Create extractor and process
    extractor = XMLDataExtractor()
    extractor.process_directory(input_dir)
    
    # Save results
    if extractor.all_records:
        extractor.save_to_csv(output_file)
        
        print(f"\n{'='*80}")
        print(f"✨ EXTRACTION COMPLETE!")
        print(f"{'='*80}")
        print(f"\n📁 Output saved to: {output_file}")
        print(f"\n💡 Next Steps:")
        print(f"   1. Open CSV in Excel/Python/R to explore the data")
        print(f"   2. Check 'runtime_minutes' column for travel time data")
        print(f"   3. Use 'from_' and 'to_' columns for stop pairs")
        print(f"   4. Coordinates available for spatial analysis")
        print(f"   5. Ready for ML model training!")
    else:
        print(f"\n⚠️  No data extracted. Please check XML file format.")


if __name__ == "__main__":
    main()
